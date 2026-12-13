# GlucoSmart · Información del proyecto

**Lema:** Vive tranquilo. Tu glucosa, en equilibrio.
**Contacto:** glucosmart@glucosmart.com · 699 699 996
**Estado:** prototipo en I+D (plan de desarrollo de 1.000.000 € y 18 meses). No es un producto sanitario autorizado.

## 1. Qué es
Gluco-Smart es un sistema cerrado de control glucémico con IA, sensor electroquímico y depósito de insulina autorrellenable. Mide la glucosa de forma continua, predice su evolución a 45 minutos y ajusta la microinfusión de insulina cada 5 minutos, bajo un supervisor de seguridad determinista. Objetivo de diseño: mantener la glucosa entre **80 y 130 mg/dL**.

## 2. Funcionamiento (lazo cerrado en 5 etapas)
1. **Sensor electroquímico:** corriente intersticial en nA.
2. **Filtrado y sanidad:** filtro EMA (α = 0,35) y validación en tiempo real (saturación, ruido, saltos bruscos).
3. **Predicción con IA:** proyección a 45 min, tendencia y modelo de insulina activa (IOB, 240 min).
4. **Capa de seguridad:** límites de dosis, tope de IOB de 4,0 U y corte preventivo bajo 85 mg/dL.
5. **Microinfusión:** pasos de 0,05 U por la cánula blanda.

Ciclo completo cada 5 minutos con registro auditable de decisiones y alarmas.

## 3. El sensor
- Filamento subcutáneo flexible y biocompatible de 6 mm, celda de **3 electrodos**: trabajo (Pt/Au), referencia Ag/AgCl y contraelectrodo.
- Capas: sustrato flexible → trazas conductoras Au/Pt y Ag/AgCl → hidrogel enzimático de glucosa oxidasa (GOx) → membrana selectiva de poliuretano.
- Potenciostato AFE con conversión nA → mg/dL.
- Modelo usado en las pruebas: sensibilidad 0,45 nA por mg/dL, corriente basal 2,0 nA, ruido σ = 1,6 nA, rango válido −1 a 400 nA, plausibilidad de glucosa 20–500 mg/dL.
- Diagnóstico activo: saturación (> 400 nA), ruido residual (σ > 12 mg/dL) y saltos bruscos (> 5 mg/dL/min). Con dato inválido no se dosifica.

## 4. Depósito, cánula y actuador
- Depósito de 250 U con puerto septum autosellante (recarga sin retirar el parche).
- Actuador de 0,05 U por paso, máximo 30 pasos por ciclo.
- Cánula PTFE de 6 mm con válvula antirretorno.
- Detección de oclusión: corte automático por encima de 18 psi; alerta de reserva baja a ≤ 15 U.

## 5. IA y seguridad
- Horizonte de predicción de 45 min, ganancia predictiva 0,65, dosis máxima 1,5 U por ciclo.
- IOB máximo seguro 4,0 U; ISF 40 mg/dL por U; ratio de carbohidratos 12 g por U.
- Suspensión total de la infusión por debajo de 85 mg/dL o ante predicción de hipoglucemia.
- Fail-safe: cero pasos ante fallo de sensor u oclusión.

## 6. Beneficios (objetivos de diseño)
- Glucosa estable en banda estrecha 80–130 mg/dL.
- Anticipación de picos posprandiales (predicción a 45 min).
- Prevención de hipoglucemias mediante suspensión preventiva.
- Seguridad por diseño: topes de dosis e IOB, bloqueo ante sensor no fiable u oclusión.
- Menos tareas manuales: control automático cada 5 min y recarga sin retirar el parche.
- Trazabilidad completa de cada decisión.
- App móvil por BLE cifrado.
- Dosificación fina de 0,05 U.
- Desarrollo alineado con MDR 2017/745, ISO 13485, ISO 14971, IEC 62304 e IEC 60601-1.

## 7. Pruebas realizadas (simulación por software, 6 h, 72 ciclos)
**Escenario:** glucosa inicial 102 mg/dL; comida de 25 g en el min 30 y de 18 g en el min 210; fallo de sensor (saturación a 435 nA) en el ciclo 24 (min 120); oclusión de cánula (22 psi vs. umbral 18 psi) en los ciclos 40–41 (min 200–205); semilla aleatoria 42; depósito inicial de 16 U con autorrelleno activo.

| Indicador | Resultado |
|---|---|
| Ciclos dentro de 80–130 mg/dL | **72 de 72 (100 %)** |
| Glucosa real mínima / máxima | 83,6 / 129,2 mg/dL |
| Insulina total infundida | 3,60 U (3,55 U de bolos + 0,05 U de corrección) |
| Ciclos con suspensión preventiva (PRED_HIPO) | 10 (min 170–180, 240–255, 320, 325 y 335) |
| Fallo de sensor (min 120) | Detectado → FALLO_SENSOR, sin dosificación |
| Oclusión (min 200–205) | Detectada → BLOQUEO_ACTUADOR, alarma crítica |
| IOB máximo | 2,04 U (tope 4,0 U) |
| Autorrelleno | 235,5 U en el ciclo 2; volumen final 247,9 U |

**Alcance:** simulación con paciente sintético y una sola ejecución reproducible. Demuestra el comportamiento del algoritmo y de las reglas de seguridad; **no es validación clínica**.

## 8. Hoja de ruta (18 meses)
- **Fase 1 · meses 1–4:** banco in vitro, calibración del sensor en nA y electrónica AFE.
- **Fase 2 · meses 5–9:** prototipo integrado (depósito autorrellenable, cánula y motor paso a paso).
- **Fase 3 · meses 10–14:** validación de IA y seguridad (lazo cerrado y oclusión).
- **Fase 4 · meses 15–18:** dossier regulatorio, biocompatibilidad ISO 10993 y solicitud clínica.

## 9. Presupuesto (1.000.000 €)
| Partida | Importe | Entregable |
|---|---|---|
| Hardware y fluídica | 320.000 € (32 %) | 20 prototipos funcionales |
| IA y software embebido | 240.000 € (24 %) | Controlador IEC 62304 |
| Regulatorio y calidad | 180.000 € (18 %) | Dossier técnico MDR clase IIb/III |
| Ensayos preclínicos | 160.000 € (16 %) | Informe de precisión y fatiga |
| Patentes y reserva | 100.000 € (10 %) | Protección IP (PCT) y fondo de riesgo |

## 10. Normativa
MDR (UE) 2017/745 (clase IIb/III prevista) · IEC 62304 · ISO 14971 · ISO 13485 · IEC 60601-1 · ISO 10993 · ciberseguridad y cifrado BLE · liberación presupuestaria por hitos en banco in vitro.
