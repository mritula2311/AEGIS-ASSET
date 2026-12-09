"""Headless Chromium/Chrome E2E verification & screenshot capture for AEGIS v4 redesign."""
from __future__ import annotations

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:3000"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
OUT_DIR = Path(__file__).resolve().parents[1] / "deliverables" / "screenshots"


def wait_settled(page, ms: int = 2200) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(ms)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    console_errors: list[str] = []

    with sync_playwright() as p:
        launch_kw = {"headless": True}
        if CHROME_EXE.exists():
            launch_kw["executable_path"] = str(CHROME_EXE)
        browser = p.chromium.launch(**launch_kw)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.on("pageerror", lambda err: page_errors.append(f"{page.url}: {err}"))
        page.on(
            "console",
            lambda msg: console_errors.append(f"{page.url}: {msg.text}") if msg.type == "error" else None,
        )

        # 1. Executive Overview (PV_INVERTER default)
        page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
        wait_settled(page, 2800)
        body = page.inner_text("body")
        for sec in ["PORTFOLIO", "ASSET INTELLIGENCE", "DIAGNOSTICS", "AI INVESTIGATION", "ENGINEERING", "GOVERNANCE"]:
            assert sec in body.upper(), f"Missing sidebar group: {sec}"
        assert "WITHHELD" in body or "UNAVAILABLE" in body, "Missing honest withheld provenance on Executive Overview"
        assert "API OK" in body, "Backend API indicator did not report API OK"

        # Verify sidebar collapse & restore
        collapse_btn = page.locator('button[title="Collapse Sidebar"]')
        collapse_btn.click()
        page.wait_for_timeout(250)
        assert page.locator("aside").first.bounding_box()["width"] <= 80
        page.locator('button[title="Expand Sidebar"]').click()
        page.wait_for_timeout(250)
        page.screenshot(path=str(OUT_DIR / "01_executive_overview_pv.png"), full_page=False)

        # 2. Impacting Parameters Drawer ("Why This Prediction?")
        page.get_by_role("button", name="Impacting Parameters", exact=True).click()
        wait_settled(page, 2500)
        drawer_txt = page.inner_text("body")
        assert "why this prediction" in drawer_txt.lower(), f"Drawer failed to render: {drawer_txt[-500:]}"
        page.screenshot(path=str(OUT_DIR / "02_impacting_parameters_drawer.png"), full_page=False)
        page.get_by_role("button", name="Close Impacting Parameters Drawer").click()
        page.wait_for_timeout(300)

        # 3. Category Switching -> POWER_TRANSFORMER & BESS
        cat_sel = page.get_by_label("Global Asset Category Selector")
        cat_sel.select_option("POWER_TRANSFORMER")
        page.get_by_text("Insulation RUL").wait_for(timeout=10000)
        wait_settled(page, 1200)
        tx_body = page.inner_text("body")
        assert "TRF-ETTh2-01" in tx_body or "ETTh2" in tx_body, tx_body[:600]
        assert "INSUFFICIENT EVIDENCE" in tx_body.upper() or "NOT VALIDATED" in tx_body.upper(), tx_body[:600]
        page.screenshot(path=str(OUT_DIR / "03_overview_transformer.png"), full_page=False)

        cat_sel.select_option("BESS")
        page.get_by_text("Cell SOH_Q Health").wait_for(timeout=10000)
        wait_settled(page, 1200)
        bess_body = page.inner_text("body")
        assert "B0005" in bess_body or "BESS" in bess_body, bess_body[:600]
        page.screenshot(path=str(OUT_DIR / "04_overview_bess.png"), full_page=False)

        # Reset back to PV_INVERTER
        cat_sel.select_option("PV_INVERTER")
        wait_settled(page, 2000)

        # 4. Visit all major routes, assert zero error banners, and capture screenshots
        routes = [
            ("/derating", "05_derating_now_split.png", "Derating & Performance"),
            ("/thermal", "06_thermal_withheld.png", "WITHHELD"),
            ("/transformers", "07_transformer_intelligence.png", "ETTh2"),
            ("/bess", "08_bess_intelligence.png", "B0005"),
            ("/agents", "09_agent_workflow.png", "No Simulated Animation Policy"),
            ("/site-overview", "10_site_overview.png", "LOCATION_UNAVAILABLE"),
            ("/sensor-reliability", "11_sensor_reliability.png", "Sensor Reliability"),
            ("/fault-analysis", "12_fault_anomaly_analysis.png", "Operating Regimes"),
            ("/investigation-history", "13_investigation_history.png", "Investigation History"),
            ("/model-lab", "14_model_comparison.png", "MAE"),
            ("/model-applicability", "15_model_applicability.png", "Model Applicability"),
            ("/engineering-parameters", "16_engineering_parameters.png", "Parameters Registry"),
            ("/reliability", "17_ageing_and_rul.png", "Remaining Useful Life"),
            ("/reports", "18_reports_and_exports.png", "Export Format"),
        ]
        checked_routes = []
        for path, shot, expected_token in routes:
            page.goto(f"{BASE_URL}{path}", wait_until="domcontentloaded")
            wait_settled(page, 2200)
            txt = page.inner_text("body")
            assert "Backend error:" not in txt, f"Backend error on {path}: {txt[:300]}"
            assert expected_token.lower() in txt.lower(), f"Missing `{expected_token}` on {path}"
            page.screenshot(path=str(OUT_DIR / shot), full_page=False)
            checked_routes.append({"route": path, "screenshot": shot, "verified_token": expected_token})

        # 5. Light theme screenshot on Executive Overview
        page.goto(f"{BASE_URL}/", wait_until="domcontentloaded")
        wait_settled(page, 2000)
        page.get_by_title("Toggle Dark / Light Theme").click()
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT_DIR / "19_executive_overview_light_theme.png"), full_page=False)
        # Switch back to Dark Theme for remaining analytics screenshots
        page.get_by_title("Toggle Dark / Light Theme").click()
        page.wait_for_timeout(300)

        # 6. Multi-Resolution Performance Tabs, Resolution/Correlation Switching & Full-Screen Modal
        page.goto(f"{BASE_URL}/performance", wait_until="domcontentloaded")
        wait_settled(page, 2500)
        perf_txt = page.inner_text("body")
        assert "AC Active Power vs Time" in perf_txt

        # Verify Full-Screen Modal works on Preserved Overview chart
        page.locator('button[title="Open Full-Screen Chart"]').first.click()
        page.wait_for_timeout(400)
        assert page.get_by_role("button", name="Close Full-Screen Chart").is_visible()
        page.screenshot(path=str(OUT_DIR / "26_fullscreen_chart_modal.png"), full_page=False)
        page.get_by_role("button", name="Close Full-Screen Chart").click()
        page.wait_for_timeout(300)

        # Electrical Tab
        page.get_by_role("tab", name="Electrical & Operating Scatters").click()
        wait_settled(page, 1800)
        assert "Three-Phase Electrical Metering Convention" in page.inner_text("body")
        page.screenshot(path=str(OUT_DIR / "20b_performance_electrical_scatters.png"), full_page=False)

        # Multi-Resolution Trends Tab + Resolution Switch to Weekly & Hourly
        page.get_by_role("tab", name="Multi-Resolution Trends, IQR/MAD & Boxplots").click()
        page.get_by_text("Never silently interpolated").wait_for(timeout=15000)
        page.get_by_label("Backend Time Resolution").select_option("weekly")
        page.get_by_text("WEEKLY Mean, Median, IQR Band").wait_for(timeout=15000)
        wait_settled(page, 800)
        stat_txt = page.inner_text("body")
        assert "Never silently interpolated" in stat_txt
        page.screenshot(path=str(OUT_DIR / "20_performance_stats_trends.png"), full_page=False)
        page.get_by_label("Backend Time Resolution").select_option("daily")
        page.get_by_text("DAILY Mean, Median, IQR Band").wait_for(timeout=15000)

        # Rankings & Unit-Grouped Slopes Tab
        page.get_by_role("tab", name="Severity & Unit-Grouped Slopes").click()
        page.get_by_text("PROVISIONAL_SCREENING_SCORE").wait_for(timeout=15000)
        wait_settled(page, 800)
        rk_txt = page.inner_text("body")
        assert "PROVISIONAL_SCREENING_SCORE" in rk_txt
        page.screenshot(path=str(OUT_DIR / "21_performance_rankings_slopes.png"), full_page=False)

        # Heatmaps Tab + Pearson -> Spearman Switch
        page.get_by_role("tab", name="Heatmaps & Correlations").click()
        page.get_by_label("Correlation Coefficient Method").wait_for(timeout=10000)
        page.get_by_label("Correlation Coefficient Method").select_option("spearman")
        page.get_by_text("Parameter Correlation Matrix (SPEARMAN)").wait_for(timeout=15000)
        wait_settled(page, 800)
        hm_txt = page.inner_text("body")
        assert "SPEARMAN" in hm_txt.upper()
        page.screenshot(path=str(OUT_DIR / "22_performance_heatmaps_spearman.png"), full_page=False)

        # 7. Switch global Dataset Selector -> synthetic_pv_benchmark to inspect Thermal Relationships & Efficiency Statistical Bands & 8-Class Anomalies
        page.goto(f"{BASE_URL}/thermal", wait_until="domcontentloaded")
        wait_settled(page, 1800)
        page.get_by_label("Global Dataset Selector").select_option("synthetic_pv_benchmark")
        page.get_by_role("tab", name="Power vs Tj / ΔT_IGBT Scatters").wait_for(timeout=15000)
        page.get_by_role("tab", name="Power vs Tj / ΔT_IGBT Scatters").click()
        page.get_by_text("ΔT_IGBT = T_j - T_air", exact=False).wait_for(timeout=15000)
        wait_settled(page, 800)
        assert "ΔT_IGBT = T_j - T_air" in page.inner_text("body")
        page.screenshot(path=str(OUT_DIR / "23_thermal_synthetic_relationships.png"), full_page=False)

        page.goto(f"{BASE_URL}/efficiency", wait_until="domcontentloaded")
        wait_settled(page, 1800)
        page.get_by_label("Global Dataset Selector").select_option("synthetic_pv_benchmark")
        page.get_by_role("tab", name="Daily/Weekly Mean, Median, IQR/MAD & Operating Scatters").wait_for(timeout=15000)
        page.get_by_role("tab", name="Daily/Weekly Mean, Median, IQR/MAD & Operating Scatters").click()
        page.get_by_text("Engineering Caution:", exact=False).wait_for(timeout=15000)
        wait_settled(page, 800)
        assert "statistical" in page.inner_text("body").lower()
        page.screenshot(path=str(OUT_DIR / "24_efficiency_statistical_bands.png"), full_page=False)

        page.goto(f"{BASE_URL}/fault-analysis", wait_until="domcontentloaded")
        wait_settled(page, 1800)
        page.get_by_label("Global Dataset Selector").select_option("synthetic_pv_benchmark")
        page.get_by_text("8-Class Persistent Change & Anomaly Taxonomy").wait_for(timeout=15000)
        wait_settled(page, 800)
        assert "8-Class Persistent Change & Anomaly Taxonomy" in page.inner_text("body")
        page.screenshot(path=str(OUT_DIR / "25_fault_8class_anomalies.png"), full_page=False)

        # Restore measured default dataset
        page.get_by_label("Global Dataset Selector").select_option("zenodo_17775544")
        wait_settled(page, 1000)

        browser.close()

    summary = {
        "base_url": BASE_URL,
        "screenshots_captured": len(list(OUT_DIR.glob("*.png"))),
        "routes_verified": checked_routes,
        "page_errors": page_errors,
        "console_errors": console_errors,
    }
    (OUT_DIR.parent / "E2E_VERIFICATION_REPORT.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    assert len(page_errors) == 0, f"Unhandled page errors: {page_errors}"
    assert len(console_errors) == 0, f"Console errors: {console_errors}"


if __name__ == "__main__":
    main()

