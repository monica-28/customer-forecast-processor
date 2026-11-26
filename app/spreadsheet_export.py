import pandas as pd


def write_xlsx(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, dataframe in sheets.items():
            sheet_name = name[:31]
            dataframe.to_excel(writer, sheet_name=sheet_name, index=False)
            writer.sheets[sheet_name].freeze_panes = "A2"
