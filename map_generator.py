import pandas as pd, folium
from folium.plugins import MarkerCluster
def get_color(hpi):
    try:
        hpi = float(hpi)
    except:
        return "#888888"
    if hpi < 50: return "#2ecc71"
    if hpi < 100: return "#f1c40f"
    if hpi < 200: return "#e67e22"
    return "#e74c3c"

def generate_map(processed_csv_path, map_output_path):
    df = pd.read_csv(processed_csv_path)
    if "latitude" not in df.columns or "longitude" not in df.columns:
        raise ValueError("Processed CSV must contain 'latitude' and 'longitude' columns.")
    df = df.dropna(subset=["latitude","longitude"])
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df = df.dropna(subset=["latitude","longitude"])
    m = folium.Map(location=[22.0,80.0], zoom_start=5, tiles="CartoDB positron")
    if "State" not in df.columns:
        df["State"] = "Unknown"
    states = df["State"].fillna("Unknown").unique()
    for state in states:
        st_df = df[df["State"].fillna("Unknown")==state]
        fg = folium.FeatureGroup(name=f"State: {state}", show=False)
        districts = st_df["District"].fillna("Unknown").unique() if "District" in st_df.columns else ["Unknown"]
        for district in districts:
            ddf = st_df[st_df.get("District","Unknown").fillna("Unknown")==district]
            mc = MarkerCluster(name=f"{state} - {district}")
            for _, row in ddf.iterrows():
                lat = row["latitude"]; lon = row["longitude"]
                hpi = row.get("HPI", None); hei = row.get("HEI", None)
                popup_html = folium.Popup(f"<b>Location:</b> {row.get('location_name','N/A')}<br><b>State:</b> {state}<br><b>District:</b> {row.get('District','N/A')}<br><b>HPI:</b> {hpi if pd.notna(hpi) else 'N/A'}<br><b>HEI:</b> {hei if pd.notna(hei) else 'N/A'}", max_width=300)
                folium.CircleMarker(location=[lat,lon], radius=6, color="#333333", fill=True, fill_color=get_color(hpi), fill_opacity=0.9, popup=popup_html).add_to(mc)
            fg.add_child(mc)
        m.add_child(fg)
    folium.LayerControl(collapsed=False).add_to(m)
    legend_html = """
     <div style="position: fixed; bottom: 50px; left: 10px; width: 180px; z-index:9999; font-size:14px;">
     <div style="background:white; padding:10px; border-radius:6px; box-shadow:0 0 6px rgba(0,0,0,0.2);">
       <b>HPI Legend</b><br>
       <i style="background:#2ecc71;width:12px;height:12px;display:inline-block;margin-right:6px"></i> HPI <50 (Good)<br>
       <i style="background:#f1c40f;width:12px;height:12px;display:inline-block;margin-right:6px"></i> 50–100 (Moderate)<br>
       <i style="background:#e67e22;width:12px;height:12px;display:inline-block;margin-right:6px"></i> 100–200 (Poor)<br>
       <i style="background:#e74c3c;width:12px;height:12px;display:inline-block;margin-right:6px"></i> >200 (Very Poor)<br>
     </div>
     </div>
     """
    m.get_root().html.add_child(folium.Element(legend_html))
    m.save(map_output_path)
    return map_output_path
