"""VeriCross 5G: dieu phoi an toan co kiem chung hinh thuc cho xe tu hanh tai giao cat khuat."""
from .model import Params, Fleet, Profile, PROFILES, evaluate, grid_check

__version__ = "1.5.0"
__all__ = ["Params", "Fleet", "Profile", "PROFILES", "evaluate", "grid_check", "__version__"]
