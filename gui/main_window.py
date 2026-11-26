from importlib.resources import path
import os, re
from pathlib import Path
from threading import Thread
from tkinter import filedialog, messagebox
import customtkinter as ctk
from app.config import DOWNLOADS_DIR, HISTORICAL_DIR, MASTER_FILE, OUTPUT_FILE, EMAIL_RECIPIENTS
from app.models import FileSelection
from app.pipeline import archive_files, run_pipeline
from app.validation import list_input_files, verify_file
from gui.dialogs import ClientChoiceDialog, PlantChoiceDialog

class ForecastApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")
        self.title("Demo Procesador Previsiones")
        self.geometry("1050x760")
        self.minsize(900, 650)

        self.folder_path = ctk.StringVar(master=self, value=str(DOWNLOADS_DIR))
        self.output_path = ctk.StringVar(master=self, value=str(OUTPUT_FILE))
        self.email_recipients = ctk.StringVar(master=self, value="; ".join(EMAIL_RECIPIENTS))
        self.status_text = ctk.StringVar(master=self, value="Selecciona o verifica los archivos")
        self.files: list[Path] = []
        self.selections: list[FileSelection] = []
        self.progress_messages: dict[Path, str] = {}
        self.result = None

        self.master_progress_active = False
        self.master_progress_value = 0.0

        self.build()
        self.load_folder(self.folder_path.get())

    def start_master_progress(self):
        self.master_progress_active = True
        self.master_progress_value = 0.0
        self.progress_bar.set(0)
        self.animate_master_progress()


    def animate_master_progress(self):
        if not self.master_progress_active:
            return

        # Se acerca gradualmente al 49 %, pero no llega al 50 %
        # hasta que la actualización termina realmente.
        if self.master_progress_value < 0.49:
            self.master_progress_value += 0.005
            self.progress_bar.set(self.master_progress_value)

        self.after(100, self.animate_master_progress)


    def stop_master_progress(self):
        self.master_progress_active = False

    def get_email_recipients(self) -> list[str]:
        raw_value = self.email_recipients.get().strip()

        if not raw_value:
            return []

        return [
            email.strip()
            for email in re.split(r"[;,]", raw_value)
            if email.strip()
        ]


    def validate_email_recipients(self, recipients: list[str]) -> bool:
        email_pattern = re.compile(
            r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
        )

        invalid_emails = [
            email
            for email in recipients
            if not email_pattern.match(email)
        ]

        if invalid_emails:
            messagebox.showerror(
                "Correo no válido",
                "Los siguientes destinatarios no son válidos:\n\n"
                + "\n".join(invalid_emails),
            )
            return False

        return True

    def build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(self, text="Demo Procesador Previsiones", font=ctk.CTkFont(size=26, weight="bold")).grid(
            row=0, column=0, padx=24, pady=(20, 8), sticky="w"
        )

        paths_frame = ctk.CTkFrame(self)
        paths_frame.grid(row=1, column=0, padx=24, pady=5, sticky="ew")
        paths_frame.grid_columnconfigure(1, weight=1)
        self.path_row(paths_frame, 0, "Carpeta previsiones descargadas", self.folder_path, self.choose_folder)
        self.path_row(paths_frame, 1, "Archivo de salida", self.output_path, self.choose_output)
        ctk.CTkLabel(paths_frame, text="Destinatarios del correo (Report previsiones)", width=155, anchor="w").grid(
            row=2, column=0, padx=(15, 5), pady=8, sticky="w"
        )
        ctk.CTkEntry(paths_frame, textvariable=self.email_recipients, placeholder_text="correo@ejemplo.com; otro@ejemplo.com").grid(
            row=2, column=1, padx=(5, 15), pady=8, sticky="ew"
        )

        actions_frame = ctk.CTkFrame(self, fg_color="transparent")
        actions_frame.grid(row=2, column=0, padx=24, pady=8, sticky="ew")
        ctk.CTkButton(actions_frame, text="Seleccionar archivos", command=self.choose_files).pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions_frame, text="Cargar carpeta", command=lambda: self.load_folder(self.folder_path.get())).pack(side="left", padx=6)
        ctk.CTkButton(
            actions_frame, text="Limpiar", fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), command=self.clear
        ).pack(side="left", padx=6)

        self.files_text = ctk.CTkTextbox(self, wrap="none")
        self.files_text.grid(row=3, column=0, padx=24, pady=5, sticky="nsew")

        bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        bottom_frame.grid(row=4, column=0, padx=24, pady=(8, 20), sticky="ew")
        bottom_frame.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(bottom_frame)
        self.progress_bar.grid(row=0, column=0, padx=(0, 15), sticky="ew")
        self.progress_bar.set(0)

        ctk.CTkLabel(bottom_frame, textvariable=self.status_text, anchor="w").grid(row=1, column=0, pady=(8, 0), sticky="ew")
        self.verify_button = ctk.CTkButton(bottom_frame, text="Verificar archivos", width=155, command=self.verify)
        self.verify_button.grid(row=0, column=1, rowspan=2, padx=5)
        self.process_button = ctk.CTkButton(bottom_frame, text="Procesar archivos", width=155, state="disabled", command=self.start)
        self.process_button.grid(row=0, column=2, rowspan=2, padx=(5, 0))

    def path_row(self, parent, row: int, label: str, variable: ctk.StringVar, command):
        ctk.CTkLabel(parent, text=label, width=155, anchor="w").grid(row=row, column=0, padx=(15, 5), pady=8, sticky="w")
        ctk.CTkEntry(parent, textvariable=variable).grid(row=row, column=1, padx=5, pady=8, sticky="ew")
        ctk.CTkButton(parent, text="Examinar", width=95, command=command).grid(row=row, column=2, padx=(5, 15), pady=8)

    def choose_folder(self):
        selected = filedialog.askdirectory(title="Seleccionar carpeta", initialdir=self.folder_path.get())
        if selected:
            self.folder_path.set(selected)
            self.load_folder(selected)

    def choose_output(self):
        current_path = Path(self.output_path.get())
        selected = filedialog.asksaveasfilename(
            title="Guardar resultado", initialdir=str(current_path.parent), initialfile=current_path.name,
            defaultextension=".xlsx", filetypes=[("Archivo Excel", "*.xlsx")]
        )
        if selected:
            self.output_path.set(selected)

    def choose_files(self):
        selected_files = filedialog.askopenfilenames(
            title="Seleccionar archivos", initialdir=self.folder_path.get(),
            filetypes=[("Archivos compatibles", "*.xlsx *.xls *.csv"), ("Todos los archivos", "*.*")]
        )
        for selected in selected_files:
            path = Path(selected)
            if path not in self.files:
                self.files.append(path)
        self.files.sort(key=lambda path: path.name.lower())
        self.invalidate_verification()
        self.refresh_file_list()
        if selected_files:
            self.status_text.set(f"{len(self.files)} archivos seleccionados")

    def load_folder(self, folder):
        self.files = list_input_files(folder)
        self.invalidate_verification()
        self.refresh_file_list()
        self.status_text.set(f"{len(self.files)} archivos cargados desde {folder}")

    def clear(self):
        self.files = []
        self.invalidate_verification()
        self.refresh_file_list()
        self.status_text.set("Selección vacía")

    def invalidate_verification(self):
        self.selections = []
        self.progress_messages = {}
        self.process_button.configure(state="disabled")
        self.progress_bar.set(0)

    def build_file_details(self, path: Path) -> str:
        if not self.result:
            return ""
        file_result = next((item for item in self.result.file_results if item.path == path), None)
        if not file_result:
            return ""

        lines = [
            f"Originales/expandidas: {file_result.source_rows}",
            f"Superan la adaptación: {file_result.adapted_rows}",
            f"Incorporadas al resultado: {file_result.mapped_rows}",
            f"Omitidas: {file_result.total_omitted_rows}",
        ]

        if file_result.omission_reasons:
            lines.append("Motivos de omisión o incidencia:")
            lines.extend(f"    - {reason}: {count}" for reason, count in file_result.omission_reasons.items())

        if file_result.warnings:
            lines.append("Advertencias:")
            lines.extend(f"    - {warning}" for warning in file_result.warnings)

        if file_result.errors:
            lines.append("Errores:")
            lines.extend(f"    - {error}" for error in file_result.errors)

        return "\n  ".join(lines)

    def refresh_file_list(self):
        self.files_text.configure(state="normal")
        self.files_text.delete("1.0", "end")
        selections_by_path = {selection.path: selection for selection in self.selections}

        for path in self.files:
            selection = selections_by_path.get(path)
            status = "Pendiente de verificar"

            if selection:
                if selection.omitted:
                    status = "Omitido manualmente por el usuario"
                elif selection.error:
                    status = f"Error de verificación: {selection.error}"
                else:
                    status = f"Cliente: {selection.client} ({selection.detection})"

            if path in self.progress_messages:
                status += f"\n  {self.progress_messages[path]}"

            details = self.build_file_details(path)
            if details:
                status += f"\n  {details}"

            self.files_text.insert("end", f"• {path.name}\n  {path}\n  {status}\n\n")

        self.files_text.configure(state="disabled")

    def verify(self):
        if not self.files:
            messagebox.showwarning("Sin archivos", "Selecciona al menos un archivo.")
            return
        if not MASTER_FILE.is_file():
            messagebox.showerror(
                "Maestro no encontrado",
                f"No se ha encontrado el archivo maestro:\n{MASTER_FILE}"
            )
            return

        selections: list[FileSelection] = []
        for path in self.files:
            selection = verify_file(path)
            if not selection.client and not selection.error:
                choice = ClientChoiceDialog(self, path.name).result
                if choice == "OMITIR" or choice is None:
                    selection.omitted = True
                    selection.detection = "manual"
                else:
                    selection.client = choice
                    selection.detection = "manual"

            if (
                selection.client
                and selection.client.upper() == "ZENTURIX"
                and not selection.omitted
                and not selection.error
            ):
                plant = PlantChoiceDialog(self, path.name).result

                if plant is None:
                    selection.omitted = True
                else:
                    selection.plant = plant

            selections.append(selection)

        self.selections = selections
        valid_count = sum(bool(item.client and not item.omitted and not item.error) for item in selections)
        omitted_count = sum(item.omitted for item in selections)
        error_count = sum(bool(item.error) for item in selections)
        self.refresh_file_list()
        self.process_button.configure(state="normal" if valid_count else "disabled")
        self.status_text.set(f"Verificación terminada: {valid_count} preparados, {omitted_count} omitidos y {error_count} con error")

    def set_running(self, running: bool):
        self.verify_button.configure(state="disabled" if running else "normal")
        valid_files = any(item.client and not item.omitted and not item.error for item in self.selections)
        self.process_button.configure(state="disabled" if running or not valid_files else "normal")

    def start(self):
        valid_selections = [
            item
            for item in self.selections
            if item.client and not item.omitted and not item.error
        ]

        if not valid_selections:
            messagebox.showwarning(
                "Sin archivos válidos",
                "Verifica los archivos antes de procesarlos.",
            )
            return

        recipients = self.get_email_recipients()

        if recipients and not self.validate_email_recipients(recipients):
            return

        output_file = Path(self.output_path.get())

        if output_file.suffix.lower() != ".xlsx":
            output_file = output_file.with_suffix(".xlsx")
            self.output_path.set(str(output_file))

        self.result = None
        self.stop_master_progress()
        self.master_progress_value = 0.0
        self.progress_bar.set(0)
        self.progress_messages = {}
        self.status_text.set("Iniciando proceso...")

        Thread(
            target=self.worker,
            args=(recipients,),
            daemon=True,
        ).start()

    def worker(self, recipients):
        try:
            self.result = run_pipeline(
                selections=self.selections,
                output_file=self.output_path.get(),
                email_recipients=recipients,
                progress_callback=self.on_progress,
            )
        except Exception as exc:
            self.result = None
            self.after(0, self.unexpected_error, exc)
            return

        self.after(0, self.finish)

    def on_progress(self, path, stage, current, total, message):
        self.after(
            0,
            self.update_progress,
            path,
            stage,
            current,
            total,
            message,
        )

    def update_progress(
        self,
        path,
        stage,
        current,
        total,
        message,
    ):
        if path:
            self.progress_messages[path] = message

        self.refresh_file_list()
        self.status_text.set(message)

        if stage == "maestro":
            if current == 0:
                self.start_master_progress()
            else:
                self.stop_master_progress()
                self.progress_bar.set(0.5)
            return

        if stage == "error":
            self.stop_master_progress()
            return

        if stage in {"archivo", "lineas", "completado"} and total:
            raw_progress = min(max(current / total, 0), 1)

            # La segunda mitad de la barra se reserva para los archivos.
            adjusted_progress = 0.5 + raw_progress * 0.45
            self.progress_bar.set(adjusted_progress)
            return

        if stage == "excel":
            if current == 0:
                self.progress_bar.set(0.95)
            else:
                self.progress_bar.set(1.0)

    def unexpected_error(self, error):
        self.stop_master_progress()
        self.set_running(False)
        self.progress_bar.set(0)
        self.status_text.set("Se ha producido un error inesperado")
        messagebox.showerror("Error inesperado", str(error))

    def build_omission_summary(self, processed_results) -> str:
        totals: dict[str, int] = {}
        for file_result in processed_results:
            for reason, count in file_result.omission_reasons.items():
                totals[reason] = totals.get(reason, 0) + count

        if not totals:
            return "No se han registrado líneas omitidas."

        ordered = sorted(totals.items(), key=lambda item: item[1], reverse=True)
        return "\n".join(f"- {reason}: {count}" for reason, count in ordered)

    def finish(self):
        self.set_running(False)
        if self.result is None:
            return
        if not self.result.success:
            self.progress_bar.set(0)
            self.status_text.set("El proceso no ha podido completarse")
            messagebox.showerror("Proceso no completado", "\n".join(self.result.errors))
            return

        self.progress_bar.set(1)
        self.refresh_file_list()

        should_archive = messagebox.askyesno(
            "Archivar archivos",
            "¿Quieres mover al histórico los archivos procesados correctamente?"
        )

        if should_archive:
            try:
                self.result.archived_files = archive_files(self.result.processed_files, HISTORICAL_DIR)
            except Exception as exc:
                messagebox.showwarning("Archivado incompleto", f"El Excel se ha generado, pero no se han podido archivar todos los archivos:\n\n{exc}")

        processed_results = [item for item in self.result.file_results if item.success]
        failed_results = [item for item in self.result.file_results if not item.success]
        omitted_files = sum(item.omitted for item in self.selections)
        source_rows = sum(item.source_rows for item in processed_results)
        adapted_rows = sum(item.adapted_rows for item in processed_results)
        mapped_rows = sum(item.mapped_rows for item in processed_results)
        skipped_rows = sum(item.total_omitted_rows for item in processed_results)
        omission_summary = self.build_omission_summary(processed_results)

        summary = (
            f"Proceso finalizado.\n\n"
            f"Archivos procesados: {len(processed_results)}\n"
            f"Archivos con error: {len(failed_results)}\n"
            f"Archivos omitidos manualmente: {omitted_files}\n\n"
            f"Líneas originales o expandidas: {source_rows}\n"
            f"Líneas que superan la adaptación: {adapted_rows}\n"
            f"Líneas incorporadas: {mapped_rows}\n"
            f"Líneas omitidas: {skipped_rows}\n\n"
            f"Motivos de omisión o incidencia:\n{omission_summary}\n\n"
            f"Cabeceras generadas: {self.result.header_records}\n"
            f"Líneas finales del Excel: {self.result.final_line_records}\n"
            f"Archivos archivados: {self.result.archived_files}\n\n"
            f"Resultado:\n{self.result.output_file}\n\n"
            f"¿Quieres abrir el resultado?"
        )

        self.status_text.set("Proceso finalizado")
        if should_archive:
            self.load_folder(self.folder_path.get())
        else:
            self.refresh_file_list()

        if self.result.errors:
            messagebox.showwarning(
            "Incidencias del proceso",
            "\n".join(self.result.errors),
        )

        if messagebox.askyesno("Resumen del proceso", summary):
            self.open_result()

    def open_result(self):
        if self.result is None or self.result.output_file is None:
            return
        output_file = Path(self.result.output_file)
        if not output_file.exists():
            messagebox.showerror("Archivo no encontrado", f"No existe el archivo:\n{output_file}")
            return
        try:
            os.startfile(output_file)
        except Exception as exc:
            messagebox.showerror("No se pudo abrir el archivo", str(exc))