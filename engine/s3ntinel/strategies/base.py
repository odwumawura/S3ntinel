from __future__ import annotations
import pandas as pd


class Strategy:
    name: str = "base"
    description: str = ""

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        """
        Generate raw position signals per bar:
         1 = Target Long
         0 = Target Flat
        -1 = Target Short
        """
        raise NotImplementedError
