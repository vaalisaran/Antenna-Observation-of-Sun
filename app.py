#!/usr/bin/env python3
"""
Solar & Lunar Observatory — Web Visualization Server
Kodaikanal Solar Observatory / IIA
Reads Excel file and serves data via REST API for animated web dashboard.
"""

from flask import Flask, jsonify, send_from_directory, request
import pandas as pd
import numpy as np
import os
import json

app = Flask(__name__, static_folder=".", static_url_path="")

# ── Helpers ──────────────────────────────────────────────────────────────────

def find_peaks(signal, min_height_factor=0.5, min_distance=10):
    """Simple peak detection."""
    peaks = []
    if len(signal) < 3:
        return peaks
    threshold = np.nanmin(signal) + (np.nanmax(signal) - np.nanmin(signal)) * min_height_factor
    i = 1
    while i < len(signal) - 1:
        if signal[i] > threshold:
            # Find local max in neighborhood
            window = signal[max(0, i-min_distance):min(len(signal), i+min_distance)]
            local_max = np.nanmax(window)
            if signal[i] == local_max:
                peaks.append({"index": int(i), "value": float(signal[i])})
                i += min_distance
                continue
        i += 1
    return peaks

def find_noise_regions(signal, noise_threshold_factor=0.1):
    """Identify noise regions (low variation, low amplitude)."""
    noise = []
    if len(signal) < 10:
        return noise
    sig_min = np.nanmin(signal)
    sig_max = np.nanmax(signal)
    noise_level = sig_min + (sig_max - sig_min) * noise_threshold_factor
    
    in_noise = False
    start = 0
    for i, v in enumerate(signal):
        if v <= noise_level and not in_noise:
            in_noise = True
            start = i
        elif v > noise_level and in_noise:
            in_noise = False
            if i - start > 5:
                noise.append({"start": int(start), "end": int(i)})
    if in_noise and len(signal) - start > 5:
        noise.append({"start": int(start), "end": int(len(signal) - 1)})
    return noise

@app.route("/")
def index():
    return send_from_directory(".", "solar_dashboard.html")

@app.route("/api/load", methods=["POST"])
def load_excel():
    """Load Excel file by path sent from client."""
    data = request.get_json()
    file_path = data.get("path", "")
    
    if not os.path.exists(file_path):
        return jsonify({"error": f"File not found: {file_path}"}), 404
    
    try:
        # Try reading the sheet
        df = pd.read_excel(file_path, sheet_name=0)
        df.columns = [c.strip() for c in df.columns]
        
        # Detect column names flexibly
        time_col = None
        intensity_col = None
        for c in df.columns:
            cl = c.lower()
            if "intensity" in cl or "signal" in cl:
                intensity_col = c
            if "ist" in cl and time_col is None:
                time_col = c
            elif "utc" in cl and time_col is None:
                time_col = c
            elif "time" in cl and time_col is None:
                time_col = c
        
        if intensity_col is None:
            # Take last numeric column
            numeric_cols = df.select_dtypes(include=np.number).columns.tolist()
            if numeric_cols:
                intensity_col = numeric_cols[-1]
        
        if time_col is None and len(df.columns) >= 2:
            time_col = df.columns[1]
        
        times = df[time_col].astype(str).tolist() if time_col else [str(i) for i in range(len(df))]
        intensity = df[intensity_col].astype(float).tolist() if intensity_col else []
        
        # Remove NaN
        clean_times = []
        clean_intensity = []
        for t, v in zip(times, intensity):
            if not np.isnan(v):
                clean_times.append(t)
                clean_intensity.append(v)
        
        signal_arr = np.array(clean_intensity)
        peaks = find_peaks(signal_arr)
        noise_regions = find_noise_regions(signal_arr)
        
        # Statistics
        stats = {
            "min": float(np.nanmin(signal_arr)) if len(signal_arr) > 0 else 0,
            "max": float(np.nanmax(signal_arr)) if len(signal_arr) > 0 else 0,
            "mean": float(np.nanmean(signal_arr)) if len(signal_arr) > 0 else 0,
            "std": float(np.nanstd(signal_arr)) if len(signal_arr) > 0 else 0,
            "count": len(signal_arr),
        }
        
        # Date info
        date_col = None
        for c in df.columns:
            if "date" in c.lower():
                date_col = c
                break
        obs_date = str(df[date_col].iloc[0]) if date_col and len(df) > 0 else "Unknown"
        
        return jsonify({
            "times": clean_times,
            "intensity": clean_intensity,
            "peaks": peaks,
            "noise_regions": noise_regions,
            "stats": stats,
            "obs_date": obs_date,
            "columns": list(df.columns),
            "rows": len(clean_times),
        })
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/demo")
def demo_data():
    """Generate demo Solar transit data for testing without a real file."""
    np.random.seed(42)
    n = 500
    t = np.linspace(0, 1, n)
    
    # Simulate a solar transit with Gaussian peak + noise
    noise = np.random.normal(0, 0.02, n)
    baseline = 0.05 + noise * 0.5
    
    # Main solar peak (transit)
    peak1 = 0.95 * np.exp(-((t - 0.5) ** 2) / (2 * 0.03 ** 2))
    # Secondary smaller peak
    peak2 = 0.3 * np.exp(-((t - 0.35) ** 2) / (2 * 0.02 ** 2))
    
    signal = baseline + peak1 + peak2 + noise * 0.1
    signal = np.clip(signal, 0, 1)
    
    # Times: 06:00 to 18:00 IST
    from datetime import datetime, timedelta
    start = datetime(2026, 2, 25, 6, 0, 0)
    times = [(start + timedelta(seconds=i * 86400 // n)).strftime("%H:%M:%S") for i in range(n)]
    
    signal_arr = signal
    peaks = find_peaks(signal_arr, min_height_factor=0.6, min_distance=20)
    noise_regions = find_noise_regions(signal_arr, noise_threshold_factor=0.08)
    
    stats = {
        "min": float(np.nanmin(signal_arr)),
        "max": float(np.nanmax(signal_arr)),
        "mean": float(np.nanmean(signal_arr)),
        "std": float(np.nanstd(signal_arr)),
        "count": n,
    }
    
    return jsonify({
        "times": times,
        "intensity": signal.tolist(),
        "peaks": peaks,
        "noise_regions": noise_regions,
        "stats": stats,
        "obs_date": "2026-02-25",
        "columns": ["Date", "Time (IST)", "Sun Intensity (a.u)"],
        "rows": n,
        "is_demo": True,
    })

if __name__ == "__main__":
    print("=" * 60)
    print("  🌞 Solar Observatory Web Dashboard Server")
    print("  Kodaikanal Solar Observatory / IIA")
    print("=" * 60)
    print("  Open your browser: http://localhost:5050")
    print("  Press Ctrl+C to stop")
    print("=" * 60)
    app.run(debug=False, port=8050, host="0.0.0.0")