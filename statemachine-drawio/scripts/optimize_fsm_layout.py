"""Align FSM node positions per connection-optimizer layout constants."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DRAWIO_PATH = ROOT / "firmware-upgrade-flow.drawio"

STATE_W = 240
STATE_H = 118
GAP = 200
UPG_X = 420
UPG_Y = 55
INNER_X = 50
MAIN_ABS_X = UPG_X + INNER_X

STATE_IDS = [
    "fsm_connect",
    "fsm_load",
    "fsm_send_ui_touch",
    "fsm_wait_flash",
    "fsm_send_wifi",
    "fsm_wait_wifi",
    "fsm_wait_touch",
    "fsm_wait_ui",
    "fsm_verify",
]


def compute_layout() -> dict[str, int | float]:
    rel_ys: list[int] = []
    y = 70
    for index in range(len(STATE_IDS)):
        rel_ys.append(y)
        if index < len(STATE_IDS) - 1:
            y += STATE_H + GAP
    label_positions = {
        "fsm_lbl_xfer": (rel_ys[1] + STATE_H + rel_ys[2]) // 2 - 10,
        "fsm_lbl_wait": (rel_ys[4] + STATE_H + rel_ys[5]) // 2 - 10,
    }
    choice_rel_y = rel_ys[-1] + STATE_H + 50
    upg_height = choice_rel_y + 36 + 80
    abs_centers = {sid: UPG_Y + ry + STATE_H // 2 for sid, ry in zip(STATE_IDS, rel_ys)}
    choice_abs_y = UPG_Y + choice_rel_y + 18
    verify_bottom_abs = UPG_Y + rel_ys[-1] + STATE_H
    error_x = MAIN_ABS_X + STATE_W + GAP
    error_y = verify_bottom_abs + GAP
    success_x = MAIN_ABS_X + (STATE_W - 46) // 2
    success_y = choice_abs_y + 18 + GAP
    return {
        "rel_ys": rel_ys,
        "label_positions": label_positions,
        "choice_rel_y": choice_rel_y,
        "upg_height": upg_height,
        "error_x": error_x,
        "error_y": error_y,
        "success_x": success_x,
        "success_y": success_y,
        "choice_abs_y": choice_abs_y,
    }


def apply_layout(text: str, layout: dict) -> str:
    rel_ys: list[int] = layout["rel_ys"]
    upg_height: int = layout["upg_height"]
    text = re.sub(
        r'(<mxCell id="fsm_upgrading"[^>]*>\s*<mxGeometry x=")\d+(" y=")55(" width=")340(" height=")\d+(" as="geometry"/>)',
        rf'\g<1>{UPG_X}\g<2>55\g<3>340\g<4>{upg_height}\g<5>',
        text,
        count=1,
    )
    for sid, ry in zip(STATE_IDS, rel_ys):
        pattern = (
            rf'(<mxCell id="{sid}"[^>]*>\s*<mxGeometry x="50" y=")\d+'
            rf'(" width="240"(?: height="118")? as="geometry"/>)'
        )
        text = re.sub(pattern, rf'\g<1>{ry}\g<2>', text, count=1)
    for lid, ly in layout["label_positions"].items():
        pattern = (
            rf'(<mxCell id="{lid}"[^>]*>\s*<mxGeometry x="50" y=")\d+'
            rf'(" width="240" height="20" as="geometry"/>)'
        )
        text = re.sub(pattern, rf'\g<1>{ly}\g<2>', text, count=1)
    text = re.sub(
        r'(<mxCell id="fsm_choice_verify"[^>]*>\s*<mxGeometry x="152" y=")\d+(" width="36" height="36" as="geometry"/>)',
        rf'\g<1>{layout["choice_rel_y"]}\g<2>',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_success_outer"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+(" width="46" height="46" as="geometry"/>)',
        rf'\g<1>{layout["success_x"]}\g<2>{layout["success_y"]}\g<3>',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_error"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+(" width="240"(?: height="118")? as="geometry"/>)',
        rf'\g<1>{layout["error_x"]}\g<2>{layout["error_y"]}\g<3>',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_idle"[^>]*>\s*<mxGeometry x="30" y=")\d+(" width="240" height="118" as="geometry"/>)',
        r'\g<1>120\g<2>',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_root_init"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+(" width="20" height="20" as="geometry"/>)',
        r'\g<1>140\g<2>88\g<3>',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_upg_init"[^>]*>\s*<mxGeometry x=")\d+(" y=")\d+(" width="20" height="20" as="geometry"/>)',
        r'\g<1>159\g<2>38\g<3>',
        text,
        count=1,
    )
    page_h = max(layout["success_y"] + 200, layout["error_y"] + 200, 3200)
    text = re.sub(
        r'pageWidth="\d+" pageHeight="\d+"',
        f'pageWidth="1200" pageHeight="{page_h}"',
        text,
        count=1,
    )
    note = (
        "&lt;b&gt;连线优化规则&lt;/b&gt;&#xa;"
        "• 主路径：上→下 · fail：右→error bus&#xa;"
        "• progress：左环 · RETRY：顶廊 · return/CANCEL：左廊&#xa;"
        "• 正交 6pt / 16pt · 间距 ≥200 px"
    )
    text = re.sub(
        r'(<mxCell id="fsm_note" value=")[^"]+(")',
        rf'\1{note}\2',
        text,
        count=1,
    )
    text = re.sub(
        r'(<mxCell id="fsm_note"[^>]*>\s*<mxGeometry x="30" y=")\d+(" width="200" height=")\d+(" as="geometry"/>)',
        rf'\g<1>{layout["success_y"] + 80}\g<2>120\g<3>',
        text,
        count=1,
    )
    return text


def main() -> None:
    layout = compute_layout()
    text = DRAWIO_PATH.read_text(encoding="utf-8")
    updated = apply_layout(text, layout)
    DRAWIO_PATH.write_text(updated, encoding="utf-8")
    print(f"Layout optimized: upg_height={layout['upg_height']}, error=({layout['error_x']},{layout['error_y']})")


if __name__ == "__main__":
    main()
