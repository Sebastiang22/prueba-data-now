## Prueba 01 — Predicción de series X, Y y Z

### Objetivo
Describir el flujo implementado en el notebook `prueba_01/prediccion_contructora.ipynb` para analizar series temporales (X, Y, Z), entrenar modelos de pronóstico y generar archivos de salida con las predicciones y un consolidado para precios de equipos.

### Datos de entrada
- **Ubicación**: `prueba_01/datos/`
- **Archivos**: `X.csv`, `Y.csv`, `Z.csv`
- **Estructura esperada**: columna de fecha y columna de valor (el notebook usa `Price` como variable objetivo). Las fechas deben poder parsearse y estar ordenadas temporalmente.

### Metodología aplicada
- **Análisis exploratorio temporal (EDA)**:
  - Descomposición estacional con STL (`statsmodels.tsa.seasonal.STL`).
  - Visualización de la serie con medias móviles y ventanas de suavizado.
- **Modelado y pronóstico**:
  - Prophet (`prophet.Prophet`): se preparan columnas con la convención `ds`/`y` y se entrena un modelo base para cada serie.
  - Modelos basados en árboles (scikit-learn): `RandomForestRegressor`, `HistGradientBoostingRegressor`, `GradientBoostingRegressor` con construcción de variables rezagadas (lags) y validación temporal (`TimeSeriesSplit` cuando aplica).
  - Métricas evaluadas: MSE, MAE y R² para seleccionar el mejor desempeño por serie.
  - Horizonte de pronóstico por defecto: 36 períodos (mensual, de acuerdo con el uso de periodo estacional 12 en algunas rutinas).
- **Selección del mejor modelo por serie** y generación de predicciones futuras.
- **Integración de resultados** para un consolidado de precios de equipos a partir de los pronósticos de X, Y y Z.

### Salidas generadas
- `mejor_modelo_predicciones_serie_x.csv`
- `mejor_modelo_predicciones_serie_y.csv`
- `mejor_modelo_predicciones_serie_z.csv`
- `predicciones_precios_equipos_completas.csv` (consolidado de resultados)

Estos archivos se escriben en `prueba_01/` cuando se ejecutan las celdas correspondientes del notebook.

### Cómo ejecutar el notebook
1. Crear y activar un entorno virtual (opcional pero recomendado):
```bash
python -m venv .venv
.\.venv\Scripts\activate
```
2. Instalar dependencias mínimas:
```bash
pip install pandas numpy matplotlib seaborn statsmodels prophet scikit-learn
```
3. Abrir `prueba_01/prediccion_contructora.ipynb` en Jupyter/VS Code y ejecutar las celdas en orden. Al finalizar, se habrán generado los archivos de salida listados arriba.

### Estructura relevante
```text
prueba_01/
├─ datos/
│  ├─ X.csv
│  ├─ Y.csv
│  └─ Z.csv
├─ prediccion_contructora.ipynb
├─ mejor_modelo_predicciones_serie_x.csv
├─ mejor_modelo_predicciones_serie_y.csv
├─ mejor_modelo_predicciones_serie_z.csv
└─ predicciones_precios_equipos_completas.csv
```

### Notas y supuestos
- Se asume periodicidad mensual para algunos procedimientos (p. ej., ventana estacional 12), coherente con un horizonte de 36 meses.
- La columna objetivo es `Price`. Asegúrate de que las columnas de fecha/valor cumplan con el formato esperado; el notebook realiza renombrados para Prophet cuando corresponde.
- Los gráficos de EDA y pronóstico se generan durante la ejecución del notebook.


