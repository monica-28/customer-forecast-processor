import customtkinter as ctk

class ClientChoiceDialog(ctk.CTkToplevel):
    def __init__(self, parent, filename: str):
        super().__init__(parent)
        self.result: str | None = None
        self.title("Seleccionar cliente")
        self.geometry("470x220")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(
            self,
            text="No se ha podido identificar el cliente",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(25, 8))

        ctk.CTkLabel(self, text=filename, wraplength=420).pack(pady=(0, 20))
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack()

        for text, value in (("NOREVIA", "NOREVIA"), ("Veltrixa", "VELTRIXA"), ("Zenturix", "ZENTURIX"), ("Omitir", "OMITIR")):
            ctk.CTkButton(
                button_frame,
                text=text,
                width=120,
                command=lambda selected=value: self.choose(selected),
            ).pack(side="left", padx=6)

        self.protocol("WM_DELETE_WINDOW", lambda: self.choose("OMITIR"))
        self.wait_window()

    def choose(self, value: str) -> None:
        self.result = value
        self.grab_release()
        self.destroy()

class PlantChoiceDialog(ctk.CTkToplevel):
    def __init__(self, parent, filename: str):
        super().__init__(parent)

        self.result: str | None = None

        self.title("Seleccionar planta")
        self.geometry("400x200")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(
            self,
            text="Selecciona la planta de ZENTURIX",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(25, 8))

        ctk.CTkLabel(
            self,
            text=filename,
            wraplength=350,
        ).pack(pady=(0, 20))

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack()

        for text, value in (
            ("Brumalta", "BRUMALTA"),
            ("Valdoria", "VALDORIA"),
        ):
            ctk.CTkButton(
                button_frame,
                text=text,
                width=130,
                command=lambda selected=value: self.choose(selected),
            ).pack(side="left", padx=6)

        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.wait_window()

    def choose(self, value: str) -> None:
        self.result = value
        self.grab_release()
        self.destroy()

    def cancel(self) -> None:
        self.result = None
        self.grab_release()
        self.destroy()