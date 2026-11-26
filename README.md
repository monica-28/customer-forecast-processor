# Procesador de previsiones de clientes

Aplicación Python para normalizar previsiones semanales y mensuales, cruzarlas con un maestro de artículos y exportarlas a Excel. La versión de demostración usa tres clientes ficticios: **Norevia**, **Veltrixa** y **Zenturix**. Los datos de ejemplo se generan desde cero.

## Ejecutar la demostración

Desde la raíz del proyecto, con Python 3.10 o posterior:

```sh
python -m pip install -r requirements.txt
python demo.py mi_demo
```

Usa un nombre de carpeta nuevo. El comando genera entradas con fechas relativas al día de ejecución, incorpora capturas históricas ficticias y ejecuta el flujo completo sin configurar correo. Las muestras de una ejecución ya están en `examples/inputs/` y `examples/outputs/`.

| Entrada | Contenido |
| --- | --- |
| `downloads/norevia_orders.csv` | Pedidos semanales con dos fechas de recogida, una calculada desde la entrega |
| `downloads/veltrixa_forecast.xlsx` | Demanda mensual distribuida en columnas |
| `downloads/zenturix_forecast.xlsx` | Previsión semanal de Brumalta y una línea de pedido sin marca de previsión |
| `Maestro_Previsiones.xlsx` | Maestro local con equivalencias, previsiones vigentes y albaranes |
| `Transportes y notificaciones.csv` | Una expedición ficticia de Norevia |
| `previsiones/forecast_history.csv` | Capturas ficticias de partida para comparar T‑0, T‑4 y T‑8 |

| Salida | Contenido |
| --- | --- |
| `importar_erp_previsiones.xlsx` | Cabeceras y líneas con la estructura técnica de importación |
| `report_forecast_changes.xlsx` | Cambios frente a la previsión vigente |
| `forecast_accuracy.xlsx` | Precisión acumulada frente a T‑0 y a albaranes de periodos cerrados |
| `upcoming_sales.xlsx` | Próximas entregas, últimos albaranes y expediciones de Norevia |

## Interfaz gráfica

Copia el contenido de `mi_demo/inputs/` a la carpeta local `data/` de una copia limpia del proyecto y ejecuta `python main_gui.py`. Procesa los archivos de `data/downloads/` y selecciona **Brumalta** si se solicita la planta de Zenturix. Los informes se escriben en `data/processed/`. El maestro de demostración es un Excel estático.

Para habilitar el correo se necesita configurar `FORECAST_EMAIL_SENDER`, `FORECAST_GMAIL_PASSWORD` y seleccionar destinatarios en la aplicación. La demostración por consola no habilita el envío.

```sh
python test_forecast_rules.py
```

## Archivos locales y publicación

- `data/`, cachés de Python, archivos temporales de Excel y configuraciones locales se excluyen con `.gitignore`. Si alguno ya está registrado en un repositorio, `.gitignore` no lo retira de los commits.
- Las copias antiguas del informe y los ZIP de importaciones previas son archivos de trabajo. Guarda los que necesitas para auditoría o reconstrucción fuera del repositorio.
- `backfill_history.py` es una utilidad opcional para reconstruir instantáneas desde exportaciones anteriores. La ejecución normal y la demo funcionan sin ella. Si la utilizas, apunta `--output-dir` a una carpeta separada para evitar sobrescribir tu histórico.
