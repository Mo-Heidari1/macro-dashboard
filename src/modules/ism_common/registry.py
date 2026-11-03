"""ISM modules the shared scripts can target with --module."""

from src.modules.ism_manufacturing import config as manufacturing
from src.modules.ism_services import config as services

MODULES = {"manufacturing": manufacturing, "services": services}
DEFAULT = "manufacturing"
