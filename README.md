## Hallazgos y Procesamiento de Datos

Este documento sirve como bitácora viva para registrar hallazgos sobre los datos, decisiones de procesamiento y resultados clave. Actualízalo conforme avances con el análisis en `notebook.ipynb`.

### Objetivo

- **Unificar esquema** de los datasets a `Date` (datetime) y `Price` (float)
- **Perfilar la calidad** (nulos, duplicados, outliers, memoria)
- **Documentar decisiones** y próximos pasos

### Conjuntos de datos

- Carpeta de origen: `prueba_tecnica_01/datos`
- Archivos: `X.csv`, `Y.csv`, `Z.csv`

### Esquema estandarizado

- `Date`: fecha/hora normalizada con `pd.to_datetime(..., errors="coerce")`
- `Price`: numérico normalizado con `pd.to_numeric(..., errors="coerce")`
- Filas inválidas (nulas en `Date` o `Price`) se eliminan; se remueven duplicados exactos; se ordena por `Date`.

### Proceso actual (pipeline resumido)

1. Lectura robusta de CSV (intenta `utf-8` y cae a `latin-1` si es necesario)
2. Detección de separador por archivo: `Y.csv` usa `;`, los demás `,`
3. Normalización de esquema a columnas `Date`, `Price`
4. Limpieza básica (nulos/duplicados), orden por `Date`
5. Perfilado: métricas generales, numéricas, categóricas, outliers (IQR), correlaciones
6. Exportes a `outputs/<dataset>/` y figuras en `outputs/figures/`

### Hallazgos actuales (pre-normalización completa de Y)

- **X**
  - 9,144 filas, 2 columnas; sin nulos, sin duplicados
  - `Price`: media ≈ 51.32, distribución estable, sin outliers por IQR
  - Memoria: `Date` (object) domina; considerar `datetime64` o `category` si aplica
- **Y**
  - Leído inicialmente como una sola columna `Date;Price` por separador `;`
  - 45% nulos y muchos duplicados bajo lectura incorrecta; corregido con separador `;` y normalización
  - Requiere validar nulos/duplicados tras la normalización
- **Z**
  - 3,565 filas, 2 columnas; sin nulos, sin duplicados
  - `Price`: outliers IQR ≈ 2.55%; asimetría positiva y colas moderadas
  - Memoria: `Date` (object) domina; convertir a `datetime64`

### Decisiones y políticas

- **Tipos de datos**
  - `Date` → `datetime64[ns]` (obligatorio)
  - `Price` → `float64` (evaluar `float32` si no afecta precisión)
- **Duplicados**
  - Eliminar duplicados exactos post-normalización
- **Outliers (Z)**
  - Pendiente de decisión: mantener, winsorizar (p.ej., 1%–99%), o transformaciones (log)
- **Separadores**
  - `Y.csv` se procesa con `;` (detectado por nombre/heurística)

### Estructura de salidas

- `outputs/<dataset>/<dataset>_general.json`: métricas generales
- `outputs/<dataset>/<dataset>_numeric_summary.csv`: descriptivos numéricos
- `outputs/<dataset>/<dataset>_outliers_iqr.csv`: outliers por IQR
- `outputs/<dataset>/<dataset>_memory_usage.csv`: memoria por columna
- `outputs/<dataset>/categoricals/*.csv`: top-k categorías por columna
- `outputs/figures/*.png`: figuras (faltantes, numéricos, categóricos, correlaciones)

### Cómo reproducir

1. Abrir `prueba-data-now/notebook.ipynb`
2. Ejecutar la celda “Análisis con normalización de esquema y separador por archivo”
3. Ejecutar la celda “Re-ejecutar análisis para X, Y, Z con esquema homogeneizado”
4. Revisar `outputs/` y actualizar esta bitácora

### Pendientes sugeridos (actualiza con [x] cuando se complete)

- [ ] Validar nulos/duplicados de `Y` tras la normalización
- [ ] Decidir tratamiento de outliers en `Z` (y aplicar si procede)
- [ ] Homogeneizar zona horaria/formato de `Date` si aplica
- [ ] Evaluar reducción de memoria (`category` para fechas repetidas, `float32` en `Price`)
- [ ] Generar serie temporal consolidada X–Y–Z y comparar por rangos de fechas

### Changelog de análisis

- v0.1
  - Lectura robusta, detección de separadores, normalización de esquema
  - Perfilado y exportes iniciales para X, Y (corregido), Z

### Cobertura diaria (rango y completitud)

Se resume la cobertura diaria por dataset. Archivo fuente: `outputs/coverage_summary.csv`.

| Dataset | Inicio | Fin | Días totales | Días con datos | Cobertura |
| --- | --- | --- | ---: | ---: | ---: |
| X | 1988-06-27 | 2024-04-04 | 13059 | 13059 | 100% |
| Y | 2006-07-11 | 2024-04-04 | 6464 | 6464 | 100% |
| Z | 2010-01-01 | 2024-04-04 | 5198 | 5198 | 100% |

---

## EDA temporal — X (resumen)

- Estadísticos (niveles):
  - count=164, mean=78.33, std=25.40, min=22.74, 25%=57.20, 50%=75.15, 75%=103.62, max=125.89
- Estacionariedad:
  - ADF p=0.296 → no rechaza raíz unitaria → no estacionaria
  - KPSS p=0.023 → rechaza estacionariedad
  - Conclusión: no estacionaria en niveles
- Lectura visual:
  - Tendencia ascendente histórica; volatilidad no constante (heteroscedasticidad)
  - Estacionalidad moderada; STL separa bien tendencia/residuo
  - ACF con decaimiento lento (consistente con d>0)
- Implicaciones de modelado:
  - Diferenciación no estacional d=1; evaluar D=1 si hay patrón anual
  - Probar ARIMA/SARIMA con órdenes bajos (p,q,P,Q ∈ {0,1,2})
  - Log opcional para estabilizar varianza e intervalos

## EDA temporal — Y (resumen)

- Estadísticos (niveles):
  - count=164, mean≈554.07, std≈137.66, min=262, 25%=482, 50%=539, 75%=625, max=935
  - Outliers (z>3): 0
- Estacionariedad:
  - ADF p=0.0255 → rechaza raíz unitaria → estacionaria
  - KPSS p≈0.10 (advertencia: estadístico fuera de tabla; p real > reportado) → no rechaza estacionariedad
  - Conclusión: estacionaria en niveles (d=0)
- Lectura visual:
  - Tendencia débil o nula; volatilidad relativamente estable
  - Estacionalidad intranual moderada (boxplots mensuales, STL)
  - ACF/PACF con espigas bajas, consistente con d=0
- Implicaciones de modelado:
  - ARMA(p,q) o SARIMA(p,0,q)(P,0,Q)[12] con órdenes bajos
  - Log opcional; validar con walk‑forward (MAE/RMSE/sMAPE)
  - Comparar con Naive y Seasonal Naive

## EDA temporal — Z (resumen)

- Estadísticos (niveles):
  - count=164, mean≈2039.80, std≈374.03, min=1441.75, 25%=1774.75, 50%=1971.75, 75%=2228.50, max=3502.50
  - Outliers (z>3): 0
- Estacionariedad:
  - ADF p=0.218 → no rechaza raíz unitaria
  - KPSS p≈0.10 → no rechaza estacionariedad
  - Conclusión: señal mixta; posible near‑unit‑root o leve tendencia. Evaluar d=0 vs d=1 por backtesting.
- Lectura visual:
  - Tendencia leve a moderada; sin rupturas bruscas
  - Volatilidad relativamente estable
  - Estacionalidad intranual moderada
- Implicaciones de modelado:
  - Ruta A: SARIMA(p,0,q)(P,0,Q)[12]
  - Ruta B: SARIMA(p,1,q)(P,0/1,Q)[12]
  - Órdenes bajos; elegir por AIC/BIC y residuales (Ljung–Box)

### Notas para equipos
- E1 = 0.2·X + 0.8·Y → Y domina por peso (80%).
- E2 = (X + Y + Z)/3 → impacto balanceado (1/3 cada uno).

### Próximos pasos
- Validar d/D óptimos por walk‑forward y comparar contra Naive/Seasonal Naive.
- Generar pronósticos 36 meses (80%/95%) y componer E1/E2.
- Revisar coherencia (no negativos) y sensibilidad por escenarios (±5–20%).

## EDA temporal — E1 (0.2·X + 0.8·Y)

- Estadísticos (niveles):
  - count=164, mean≈458.92, std≈112.74, min≈218.52, 25%≈397.04, 50%≈448.34, 75%≈516.46, max≈763.27
  - Outliers (z>3): 0
- Estacionariedad:
  - ADF p=0.0239 → rechaza raíz unitaria → estacionaria
  - KPSS p≈0.10 → no rechaza estacionariedad
  - Conclusión: d=0; modelable en niveles
- Lectura visual:
  - Tendencia débil y volatilidad relativamente estable
  - Estacionalidad intranual moderada (periodicidad 12)
  - ACF/PACF con espigas acotadas, consistente con estacionariedad
- Interpretación (composición):
  - Dominio de Y (80%): E1 hereda su estacionariedad y mayor parte de la dinámica
  - X (20%) aporta variación secundaria
  - Sensibilidades: +10% en Y → ~+8% en E1; +10% en X → ~+2% en E1
- Implicaciones de modelado:
  - Opción 1 (univariante): ARMA/SARIMA con d=0, órdenes bajos (p,q,P,Q ∈ {0,1,2})
  - Opción 2 (estructural, preferida): pronosticar X y Y por separado y componer E1
  - Validación: walk‑forward; métricas MAE/RMSE/sMAPE; comparar vs Naive/Seasonal Naive
  - Intervalos: reportar bandas 80%/95% y sensibilidad a shocks en Y

## EDA temporal — E2 ((X + Y + Z)/3)

- Estadísticos (niveles):
  - count=164, mean≈890.73, std≈169.81, min≈582.79, 25%≈780.88, 50%≈881.14, 75%≈985.18, max≈1496.14
  - Outliers (z>3): 0
- Estacionariedad:
  - ADF p=0.0412 → rechaza raíz unitaria → estacionaria
  - KPSS p≈0.10 → no rechaza estacionariedad
  - Conclusión: d=0; modelable en niveles
- Lectura visual:
  - Tendencia débil; volatilidad relativamente estable
  - Estacionalidad intranual moderada (12)
  - ACF/PACF con espigas acotadas, consistente con estacionariedad
- Interpretación (composición):
  - Impacto balanceado: cada materia prima aporta 1/3
  - Sensibilidades: +10% en X, Y o Z → ~+3.3% en E2 (ceteris paribus)
  - Suaviza shocks idiosincráticos de una sola materia prima
- Implicaciones de modelado:
  - Opción 1 (univariante): ARMA/SARIMA con d=0 y términos estacionales
  - Opción 2 (estructural, preferida): pronosticar X, Y, Z por separado y componer E2
  - Validación: walk‑forward; MAE/RMSE/sMAPE; comparar vs Naive/Seasonal Naive

## Conclusiones generales de EDA y plan de forecasting (36 meses)

### Hallazgos clave por serie
- **X**
  - No estacionaria en niveles (ADF no rechaza, KPSS rechaza).
  - Estacionalidad moderada; volatilidad variable.
  - Requiere diferenciación no estacional `d=1`; evaluar `D=1` (12) si procede.
- **Y**
  - Estacionaria en niveles (ADF rechaza, KPSS no rechaza).
  - Estacionalidad intranual moderada; volatilidad estable.
  - Modelable con `d=0`.
- **Z**
  - Señal mixta (ADF no rechaza, KPSS no rechaza): posible near‑unit‑root o leve tendencia.
  - Evaluar rutas `d=0` vs `d=1` y decidir por validación temporal.
- **E1 = 0.2·X + 0.8·Y**
  - Estacionaria (`d=0`); dominada por Y.
  - Sensibilidad: +10% en Y → ~+8% en E1; +10% en X → ~+2% en E1.
- **E2 = (X + Y + Z)/3**
  - Estacionaria (`d=0`); impacto balanceado.
  - Sensibilidad: +10% en X, Y o Z → ~+3.3% en E2.

### Decisiones de modelado (recomendadas)
- **X**: SARIMA `(p,1,q)(P,D,Q)[12]` con órdenes bajos (0–2); probar log si estabiliza varianza.
- **Y**: ARMA/ SARIMA `(p,0,q)(P,0,Q)[12]` con órdenes bajos (0–2).
- **Z**: comparar SARIMA `(p,0,q)(P,0,Q)[12]` vs `(p,1,q)(P,0/1,Q)[12]`; elegir por backtesting.
- **E1 y E2**:
  - Preferido: pronosticar X, Y, Z por separado y componer (mejor interpretabilidad y escenarios).
  - Alternativo: univariante SARIMA con `d=0` y estacionalidad 12.

### Validación y métricas
- Esquema: walk‑forward (ventanas deslizantes) respetando el tiempo; evitar leakage.
- Baselines: Naive y Seasonal Naive (12) como piso de desempeño.
- Métricas: MAE, RMSE, sMAPE por horizontes 1, 3, 6, 12, 24, 36 meses.
- Diagnóstico: residuales ~ruido blanco (Ljung–Box), ACF/PACF residuales sin estructura.

### Pronóstico y reporte
- Horizonte: 36 meses; reportar punto y bandas al 80%/95%.
- Composición: aplicar fórmulas de E1/E2 a cada mes (propagar incertidumbre).
- Entregables: tablas y gráficos de históricos vs pronóstico, errores por horizonte, sensibilidad.

### Gestión de riesgo y escenarios
- Escenarios de estrés: ±5%, ±10%, ±20% en X, Y, Z (individual y conjunto).
- Enfoque por equipo:
  - E1: cubrir/monitorear Y (80%) como principal driver.
  - E2: cobertura balanceada en X, Y, Z.
- Monitoreo: recalibrar si error supera umbral o se detecta drift/cambio de régimen.

### Checklist operativo
- [ ] Datos mensualizados y alineados (índice común).
- [ ] Transformaciones/differencing justificadas por EDA y tests.
- [ ] Backtesting configurado con baselines y métricas.
- [ ] Modelos elegidos por desempeño estable (no solo mejor punto).
- [ ] Pronósticos 36m con bandas y composición E1/E2.
- [ ] Escenarios y sensibilidad documentados.
