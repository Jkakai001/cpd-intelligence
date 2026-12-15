"""Visual tokens. Commitment level is ordinal, so it uses one hue (blue) light to dark,
validated as an ordinal ramp; neutral greys mark 'not mentioned' and 'no CPD'.

Figures are built with the light tokens. `DARK` maps every light colour to its dark mode
counterpart; the HTML dashboard swaps them in the browser when the viewer picks dark mode, so
there is one palette definition for Python, the page CSS and the theme toggle.
"""

from __future__ import annotations

import base64
from importlib import resources

from cpd_intel.domain import CommitmentLevel
from cpd_intel.scoring.scorer import NO_CPD, NOT_SCREENED

SURFACE = "#ffffff"
PAGE = "#f5f6f8"
INK = "#15181c"
INK_2 = "#3b4149"
MUTED = "#69717b"
GRID = "#e2e5e9"
AXIS = "#c9ced5"
LAND = "#eceef1"  # countries outside the mapping
OCEAN = "#eaf1f7"
SERIES_1 = "#2a78d6"
FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'

LEVEL_COLORS: dict[str, str] = {
    CommitmentLevel.INDICATOR.label: "#184f95",
    CommitmentLevel.ACTIVITY.label: "#3987e5",
    CommitmentLevel.BACKGROUND.label: "#9cc2f0",
    CommitmentLevel.NONE.label: "#cfd3d9",
    NOT_SCREENED: "#e6e8ec",
    NO_CPD: "#f7f8fa",
}
LEVEL_ORDER = list(LEVEL_COLORS)  # strongest first
OUTLINE_NO_CPD = MUTED
WHITE = "#ffffff"  # marker rims and hover background; follows SURFACE in dark mode

# Light colour -> dark mode colour. In dark mode the ordinal ramp flips so the strongest
# commitment is still the colour with most contrast against the background.
DARK: dict[str, str] = {
    PAGE: "#101215",
    SURFACE: "#191c21",
    INK: "#eef0f3",
    INK_2: "#c8cdd4",
    MUTED: "#8d95a0",
    GRID: "#2b2f36",
    AXIS: "#3a3f47",
    LAND: "#23272d",
    OCEAN: "#141b24",
    SERIES_1: "#5b9cf0",
    LEVEL_COLORS[CommitmentLevel.INDICATOR.label]: "#9cc6f7",
    LEVEL_COLORS[CommitmentLevel.ACTIVITY.label]: "#4a8fe3",
    LEVEL_COLORS[CommitmentLevel.BACKGROUND.label]: "#25538f",
    LEVEL_COLORS[CommitmentLevel.NONE.label]: "#4a4f57",
    LEVEL_COLORS[NOT_SCREENED]: "#33373e",
    LEVEL_COLORS[NO_CPD]: "#1f2329",
}

UN_MAP_DISCLAIMER = (
    "The boundaries and names shown and the designations used on this map do not imply "
    "official endorsement or acceptance by the United Nations."
)


def logo_data_uri() -> str:
    """UNFPA logo as a data URI, so the HTML dashboard stays a single offline file."""
    png = resources.files("cpd_intel.viz.assets").joinpath("unfpa_logo.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def logo_path() -> str:
    return str(resources.files("cpd_intel.viz.assets").joinpath("unfpa_logo.png"))


def base_layout(title: str | None, height: int = 460) -> dict:
    top = 56 if title else 12
    return {
        "title": {
            "text": title or "",
            "font": {"size": 15, "color": INK},
            "x": 0,
            "xanchor": "left",
        },
        "font": {"family": FONT, "color": INK_2, "size": 12},
        "paper_bgcolor": SURFACE,
        "plot_bgcolor": SURFACE,
        "height": height,
        "autosize": True,
        "margin": {"l": 10, "r": 10, "t": top, "b": 10},
        "hoverlabel": {
            "bgcolor": WHITE,
            "bordercolor": GRID,
            "font": {"family": FONT, "color": INK, "size": 12.5},
        },
        "legend": {"orientation": "h", "y": -0.08, "x": 0, "font": {"color": INK_2}},
    }
