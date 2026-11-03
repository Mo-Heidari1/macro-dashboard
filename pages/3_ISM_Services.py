"""
ISM Services PMI — headline trend, sub-index heatmap, sub-index trend
selector, sector growth/contraction table, composite sanity-check, and a
monthly manual-update form (shown only when ENABLE_DATA_ENTRY is set).

Data: ISM Services Report On Business (committed in data/ism/); the full
source attribution (config SOURCE) is shown on the page. The page is drawn
by the shared renderer in ui/ism_page.py.
"""

from src.modules.ism_services import config as cfg
from ui.ism_page import render

render(cfg)
