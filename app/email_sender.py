import smtplib
from email.message import EmailMessage
from pathlib import Path


def send_forecast_report(
    sender: str,
    password: str,
    recipients: list[str],
    report_files: list[Path | str],
) -> None:
    report_files = [Path(file) for file in report_files]

    for report_file in report_files:
        if not report_file.is_file():
            raise FileNotFoundError(f"No se encuentra el informe: {report_file}")

    has_delivery_report = len(report_files) > 1

    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = "Forecast changes report / Informe de cambios en las previsiones"

    delivery_text_es = (
        "También se adjunta el informe de próximas entregas NOREVIA.\n\n"
        if has_delivery_report else ""
    )
    delivery_text_en = (
        "The NOREVIA upcoming deliveries report is also attached.\n\n"
        if has_delivery_report else ""
    )

    message.set_content(
        f"""Hola,

Adjunto el informe con los cambios significativos detectados en las previsiones.

{delivery_text_es}Un saludo,

Demo Forecast Automation

----------------------------------------

Hello,

Please find attached the report on significant forecast changes.

{delivery_text_en}Kind regards,

Demo Forecast Automation
"""
    )

    delivery_html_es = (
        """
        <p>
            También se adjunta el informe de próximas entregas NOREVIA,
            con la planificación de ventas, los últimos albaranes
            y las entregas previstas.
        </p>
        """
        if has_delivery_report else ""
    )
    delivery_html_en = (
        """
        <p>
            The NOREVIA upcoming deliveries report is also attached.
            It includes the sales plan, the latest delivery notes,
            and scheduled deliveries.
        </p>
        """
        if has_delivery_report else ""
    )

    signature_style = "font-family: Arial, sans-serif; font-size: 12px; color: #073763;"
    footer_style = "font-family: Arial, sans-serif; font-size: 11px; color: #888888;"

    message.add_alternative(
        f"""
        <html>
            <body>
                <div lang="es">
                    <p>Hola,</p>

                    <p>
                        Adjunto el informe con los cambios significativos
                        detectados en las previsiones de los próximos 6 meses.
                    </p>

                    <p>El informe incluye:</p>
                    <ul>
                        <li>Previsiones nuevas.</li>
                        <li>Aumentos superiores al 20%.</li>
                        <li>Reducciones superiores al 20%.</li>
                    </ul>

                    {delivery_html_es}

                    <p>Un saludo,</p>
                    <p style="{signature_style}">
                        <strong>Demo Forecast Automation</strong>
                    </p>
                    <p style="{footer_style}">
                        Este correo ha sido generado automáticamente.
                    </p>
                </div>

                <hr>

                <div lang="en">
                    <p>Hello,</p>

                    <p>
                        Please find attached the report on significant changes
                        to the forecasts for the next 6 months.
                    </p>

                    <p>The report includes:</p>
                    <ul>
                        <li>New forecasts.</li>
                        <li>Increases of more than 20%.</li>
                        <li>Decreases of more than 20%.</li>
                    </ul>

                    {delivery_html_en}

                    <p>Kind regards,</p>
                    <p style="{signature_style}">
                        <strong>Demo Forecast Automation</strong>
                    </p>
                    <p style="{footer_style}">
                        This email was generated automatically.
                    </p>
                </div>
            </body>
        </html>
        """,
        subtype="html",
    )

    for report_file in report_files:
        with report_file.open("rb") as file:
            message.add_attachment(
                file.read(),
                maintype="application",
                subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename=report_file.name,
            )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(sender, password)
        smtp.send_message(message)