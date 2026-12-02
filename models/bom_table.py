from dataclasses import dataclass
import pandas as pd
from typing import Optional, Tuple

@dataclass
class BOMTable:
    title:str
    page_number:int
    score:float
    dataframe:pd.DataFrame
    bbox: Optional[Tuple[float, float, float, float]] = None  # (x1, y1, x2, y2)
