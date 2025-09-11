import os, pandas as pd
STANDARDS_UG_L = {"as":10.0,"cd":3.0,"cr":50.0,"pb":10.0,"ni":20.0,"cu":1000.0,"zn":5000.0,"hg":1.0,"fe":300000.0,"mn":500000.0}
SYNONYMS = {"as":["as","arsenic"],"cd":["cd","cadmium"],"cr":["cr","chromium"],"pb":["pb","lead"],"ni":["ni","nickel"],"cu":["cu","copper"],"zn":["zn","zinc"],"hg":["hg","mercury"],"fe":["fe","iron"],"mn":["mn","manganese"]}

def find_column_for_metal(df_columns, metal):
    lower_cols = [c.lower() for c in df_columns]
    for syn in SYNONYMS[metal]:
        for idx, c in enumerate(lower_cols):
            if syn in c:
                return df_columns[idx]
    return None

def normalize_and_rename(df):
    cols_map = {}
    for metal in SYNONYMS:
        col = find_column_for_metal(df.columns, metal)
        if col:
            cols_map[col] = f"{metal}_ug_l"
    df = df.rename(columns=cols_map)
    for metal in SYNONYMS:
        cname = f"{metal}_ug_l"
        if cname not in df.columns:
            df[cname] = pd.NA
    return df

def compute_HEI(row):
    s = 0.0
    for m, S in STANDARDS_UG_L.items():
        val = row.get(f"{m}_ug_l", None)
        if pd.isna(val): continue
        s += float(val) / float(S)
    return s

def compute_HPI(row):
    numerator = 0.0; denom = 0.0
    for m, S in STANDARDS_UG_L.items():
        val = row.get(f"{m}_ug_l", None)
        if pd.isna(val): continue
        Qi = (float(val) / float(S)) * 100.0
        Wi = 1.0 / float(S)
        numerator += Wi * Qi; denom += Wi
    return numerator/denom if denom>0 else None

def compute_MI(row):
    vals = []
    for m,S in STANDARDS_UG_L.items():
        val = row.get(f"{m}_ug_l", None)
        if pd.isna(val): continue
        vals.append(float(val)/float(S))
    return sum(vals)/len(vals) if vals else 0.0

def compute_Cd(row):
    cd = 0.0
    for m in STANDARDS_UG_L:
        val = row.get(f"{m}_ug_l", None)
        if pd.isna(val): continue
        cd += float(val) / max(1.0, STANDARDS_UG_L[m])
    return cd

def process_and_compute(input_csv_path, out_dir="data/processed"):
    df = pd.read_csv(input_csv_path, parse_dates=True, dayfirst=False)
    df = normalize_and_rename(df)
    metal_cols = [f"{m}_ug_l" for m in SYNONYMS.keys()]
    for col in metal_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        metal = col.split("_")[0]
        half = STANDARDS_UG_L.get(metal, 1.0)/2.0
        df[col].fillna(half, inplace=True)
    if "latitude" not in (c.lower() for c in df.columns):
        lat_col = next((c for c in df.columns if "lat" in c.lower()), None)
        if lat_col: df["latitude"] = pd.to_numeric(df[lat_col], errors="coerce")
        else: df["latitude"] = pd.NA
    else:
        df["latitude"] = pd.to_numeric(df[[c for c in df.columns if c.lower()=="latitude"][0]], errors="coerce")
    if "longitude" not in (c.lower() for c in df.columns):
        lon_col = next((c for c in df.columns if "lon" in c.lower()), None)
        if lon_col: df["longitude"] = pd.to_numeric(df[lon_col], errors="coerce")
        else: df["longitude"] = pd.NA
    else:
        df["longitude"] = pd.to_numeric(df[[c for c in df.columns if c.lower()=="longitude"][0]], errors="coerce")
    df["HEI"] = df.apply(compute_HEI, axis=1)
    df["HPI"] = df.apply(compute_HPI, axis=1)
    df["MI"] = df.apply(compute_MI, axis=1)
    df["Cd"] = df.apply(compute_Cd, axis=1)
    ts = __import__('datetime').datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_name = f"processed_{ts}.csv"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, out_name)
    df.to_csv(out_path, index=False)
    df.to_csv(os.path.join(out_dir, "latest_processed.csv"), index=False)
    return out_path
