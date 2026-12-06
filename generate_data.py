"""Generate a synthetic 50-row college lab hardware inventory workbook with 8 deliberate anomalies."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUTPUT_PATH = Path(__file__).resolve().parent / "input_sheet.xlsx"

LAB_ITEMS: list[tuple[str, str, float, int]] = [
    ("Digital Storage Oscilloscope 100MHz", "Electronics Lab", 420.00, 8),
    ("Arbitrary Function Generator 25MHz", "Electronics Lab", 285.50, 6),
    ("Benchtop DC Power Supply 0-30V", "Electronics Lab", 165.00, 14),
    ("True-RMS Digital Multimeter", "Electronics Lab", 89.99, 25),
    ("Logic Analyzer 16-Channel USB", "Embedded Systems", 145.00, 12),
    ("Arduino Mega 2560 Rev3 Kit", "Embedded Systems", 48.50, 30),
    ("Raspberry Pi 5 8GB Lab Bundle", "Embedded Systems", 112.00, 22),
    ("ESP32-S3 DevKit Sensor Pack", "Embedded Systems", 24.75, 40),
    ("FPGA Artix-7 Training Board", "VLSI & Digital Lab", 295.00, 10),
    ("Temperature-Controlled Soldering Station", "Electronics Lab", 128.00, 15),
    ("Hot Air SMD Rework Station", "Electronics Lab", 190.00, 5),
    ("USB-C PD Programmable Power Module", "Electronics Lab", 34.00, 18),
    ("3D Printer Filament PLA 1kg Spool", "Prototyping Lab", 22.50, 35),
    ("CoreXY Enclosed 3D Printer", "Prototyping Lab", 890.00, 3),
    ("Laser Cutter Exhaust Filter Cartridge", "Prototyping Lab", 140.00, 7),
    ("Vernier Digital Caliper 150mm", "Mechanical Workshop", 39.50, 24),
    ("Precision Torque Screwdriver Set", "Mechanical Workshop", 76.00, 11),
    ("Stepper Motor NEMA 17 Driver Kit", "Robotics Lab", 32.00, 28),
    ("6-DOF Desktop Robotic Arm Kit", "Robotics Lab", 540.00, 4),
    ("LiDAR 360-Degree Scanning Sensor", "Robotics Lab", 195.00, 9),
    ("IMU 9-Axis Motion Sensor Module", "Robotics Lab", 27.50, 32),
    ("Managed Gigabit Switch 24-Port", "Networking Lab", 260.00, 6),
    ("Cat6A Ethernet Cable Tester", "Networking Lab", 68.00, 13),
    ("Software Defined Radio Transceiver", "Communications Lab", 315.00, 5),
    ("Spectrum Analyzer Handheld 3GHz", "Communications Lab", 680.00, 4),
    ("Fiber Optic Splicing Cleaver Tool", "Communications Lab", 175.00, 6),
    ("Binocular Compound Microscope", "Optics & Photonics", 495.00, 10),
    ("He-Ne Calibration Laser Module", "Optics & Photonics", 340.00, 4),
    ("Optical Breadboard Mounting Kit", "Optics & Photonics", 220.00, 7),
    ("UV-Vis Spectrophotometer Cuvette Set", "Instrumentation Lab", 64.00, 20),
    ("Analytical Balance 0.1mg Scale", "Instrumentation Lab", 750.00, 3),
    ("Ultrasonic Cleaner 6L Stainless", "Instrumentation Lab", 210.00, 5),
    ("Magnetic Stirrer Hotplate Combo", "Instrumentation Lab", 155.00, 12),
    ("Workstation GPU Compute Node", "Computing Lab", 1850.00, 4),
    ("27-Inch 4K Calibration Monitor", "Computing Lab", 390.00, 14),
    ("NVMe External SSD 2TB Scratch", "Computing Lab", 165.00, 16),
    ("UPS Battery Backup 1500VA", "Computing Lab", 230.00, 10),
    ("ESD Anti-Static Workbench Mat", "Electronics Lab", 29.00, 30),
    ("High-Voltage Differential Probe", "Power Systems Lab", 375.00, 6),
    ("Three-Phase Power Quality Meter", "Power Systems Lab", 610.00, 3),
    ("Clamp AC/DC Current Meter", "Power Systems Lab", 118.00, 15),
    ("Thermal Imaging Camera Handheld", "Power Systems Lab", 460.00, 5),
    ("Servo Motor Closed-Loop Actuator", "Robotics Lab", 135.00, 14),
    ("STM32 Nucleo-64 Development Board", "Embedded Systems", 21.00, 45),
    ("CAN Bus Protocol Analyzer", "Embedded Systems", 185.00, 7),
    ("Benchtop LCR Impedance Meter", "Electronics Lab", 330.00, 5),
    ("Precision Breadboard Jumper Bundle", "Electronics Lab", 14.50, 50),
    ("Pneumatic Gripper Test Assembly", "Robotics Lab", 275.00, 4),
    ("IoT LoRaWAN Gateway Node", "Networking Lab", 240.00, 6),
    ("Cleanroom HEPA Bench Fan Unit", "VLSI & Digital Lab", 520.00, 3),
]

STATUSES = ("In Stock", "Low Stock", "Checked Out", "Maintenance", "Ordered")


def build_inventory_dataframe() -> pd.DataFrame:
    """Build a 50-row lab inventory DataFrame containing 8 deliberate anomalies."""
    base_date = date(2026, 9, 10)
    rows: list[dict[str, object]] = []

    for idx, (item_name, category, unit_price, quantity) in enumerate(LAB_ITEMS, start=1):
        rows.append(
            {
                "item_id": f"LAB-{1000 + idx}",
                "item_name": item_name,
                "category": category,
                "quantity": quantity,
                "unit_price": round(unit_price, 2),
                "invoice_no": f"INV-2026-{1000 + idx}",
                "last_updated": (base_date + timedelta(days=idx)).isoformat(),
                "status": STATUSES[(idx - 1) % len(STATUSES)],
            }
        )

    # Inject 8 deliberate anomalies across 8 distinct rows (zero personal data).
    # 1-2: Two blank / NaN item_id values (0-based indices 6, 27 -> Excel rows 8, 29)
    rows[6]["item_id"] = None
    rows[27]["item_id"] = ""

    # 3-4: Two negative quantity values (-4, -12) (0-based indices 12, 33 -> Excel rows 14, 35)
    rows[12]["quantity"] = -4
    rows[33]["quantity"] = -12

    # 5-6: Two duplicate invoice_no entries (0-based indices 19, 40 -> Excel rows 21, 42)
    rows[19]["invoice_no"] = rows[4]["invoice_no"]   # duplicates Excel row 6 (INV-2026-1005)
    rows[40]["invoice_no"] = rows[17]["invoice_no"]  # duplicates Excel row 19 (INV-2026-1018)

    # 7-8: Two invalid last_updated date strings (0-based indices 24, 46 -> Excel rows 26, 48)
    rows[24]["last_updated"] = "2026-13-45"
    rows[46]["last_updated"] = "TBD"

    return pd.DataFrame(rows)


def generate_excel(output_path: Path = OUTPUT_PATH) -> Path:
    """Generate and save the synthetic lab inventory workbook to disk."""
    df = build_inventory_dataframe()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Lab_Inventory")
    return output_path


if __name__ == "__main__":
    path = generate_excel()
    print(f"Generated {path} with 50 rows and 8 injected anomalies.")
