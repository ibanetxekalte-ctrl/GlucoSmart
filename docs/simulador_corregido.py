from collections import deque
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from enum import Enum
import json
import math
import random
from typing import Deque, Dict, List, Optional, Tuple


class EstadoControl(str, Enum):
    ACTIVO = "ACTIVO"
    SUSPENDIDO_SEGURIDAD = "SUSPENDIDO_SEGURIDAD"
    FALLO_SENSOR = "FALLO_SENSOR"
    BLOQUEO_ACTUADOR = "BLOQUEO_ACTUADOR"


class SeveridadAlarma(str, Enum):
    INFO = "INFO"
    WARN = "WARN"
    CRIT = "CRIT"


@dataclass
class Alarma:
    codigo: str
    severidad: SeveridadAlarma
    mensaje: str


@dataclass
class DosisHistorial:
    minutos_atras: float
    unidades: float


@dataclass
class EventoComida:
    minuto_inicio: float
    gramos_carbohidratos: float
    duracion_absorcion_min: float = 90.0
    factor_carbohidratos_cr: float = 12.0


@dataclass
class ConfiguracionSensor:
    sensibilidad_na_por_mg_dl: float = 0.45
    corriente_basal_na: float = 2.0
    ruido_corriente_sigma_na: float = 1.6
    corriente_min_valida_na: float = -1.0
    corriente_max_valida_na: float = 400.0
    glucosa_min_fisica_mg_dl: float = 20.0
    glucosa_max_fisica_mg_dl: float = 500.0
    alfa_ema: float = 0.35
    ventana_diagnostico: int = 6
    max_tasa_cambio_mg_dl_min: float = 5.0
    max_ruido_residual_mg_dl: float = 12.0  # desviación típica del residuo tras ajuste lineal


@dataclass
class LecturaProcesadaSensor:
    corriente_cruda_na: float
    corriente_filtrada_na: float
    glucosa_cruda_mg_dl: float
    glucosa_filtrada_mg_dl: float
    sensor_valido: bool
    motivos_fallo: List[str] = field(default_factory=list)


class ProcesadorSensorGlucosa:
    def __init__(self, cfg: Optional[ConfiguracionSensor] = None) -> None:
        self.cfg = cfg or ConfiguracionSensor()
        self._ema_corriente_na: Optional[float] = None
        self._ultima_glucosa_valida: Optional[float] = None
        self._ultimo_minuto_valido: Optional[float] = None
        self._ventana_cruda: Deque[Tuple[float, float]] = deque(
            maxlen=max(4, self.cfg.ventana_diagnostico)
        )

    @staticmethod
    def _std_residual_lineal(puntos: List[Tuple[float, float]]) -> float:
        n = len(puntos)
        tm = sum(t for t, _ in puntos) / n
        gm = sum(g for _, g in puntos) / n
        sxx = sum((t - tm) ** 2 for t, _ in puntos)
        pend = sum((t - tm) * (g - gm) for t, g in puntos) / sxx if sxx > 0 else 0.0
        res = [g - (gm + pend * (t - tm)) for t, g in puntos]
        return math.sqrt(sum(r * r for r in res) / n)

    def corriente_a_glucosa(self, corriente_na: float) -> float:
        if self.cfg.sensibilidad_na_por_mg_dl <= 0:
            raise ValueError("La sensibilidad del sensor debe ser mayor que 0.")
        glucosa_estimada = (
            corriente_na - self.cfg.corriente_basal_na
        ) / self.cfg.sensibilidad_na_por_mg_dl
        return max(0.0, round(glucosa_estimada, 2))

    def procesar_muestra(
        self, corriente_na: float, minuto_actual: float
    ) -> LecturaProcesadaSensor:
        motivos: List[str] = []

        if math.isnan(corriente_na) or math.isinf(corriente_na):
            return LecturaProcesadaSensor(
                corriente_cruda_na=corriente_na,
                corriente_filtrada_na=0.0,
                glucosa_cruda_mg_dl=0.0,
                glucosa_filtrada_mg_dl=0.0,
                sensor_valido=False,
                motivos_fallo=["CORRIENTE_NO_FINITA (NaN/Inf)"],
            )

        if corriente_na < self.cfg.corriente_min_valida_na:
            motivos.append(
                f"CORRIENTE_BAJA ({corriente_na:.2f} nA < {self.cfg.corriente_min_valida_na:.2f} nA)"
            )
        elif corriente_na > self.cfg.corriente_max_valida_na:
            motivos.append(
                f"SATURACION_SENSOR ({corriente_na:.2f} nA > {self.cfg.corriente_max_valida_na:.2f} nA)"
            )

        glucosa_cruda = self.corriente_a_glucosa(corriente_na)

        # Muestra cruda inválida: se rechaza SIN actualizar EMA ni ventana de diagnóstico
        if motivos:
            if self._ema_corriente_na is not None:
                corr_f = round(self._ema_corriente_na, 4)
                gluc_f = self.corriente_a_glucosa(corr_f)
            else:
                corr_f, gluc_f = 0.0, 0.0
            return LecturaProcesadaSensor(
                corriente_cruda_na=round(corriente_na, 4),
                corriente_filtrada_na=corr_f,
                glucosa_cruda_mg_dl=glucosa_cruda,
                glucosa_filtrada_mg_dl=gluc_f,
                sensor_valido=False,
                motivos_fallo=motivos,
            )

        if self._ema_corriente_na is None:
            corriente_filtrada = corriente_na
        else:
            alfa = self.cfg.alfa_ema
            corriente_filtrada = (
                alfa * corriente_na + (1.0 - alfa) * self._ema_corriente_na
            )

        self._ema_corriente_na = corriente_filtrada
        corriente_filtrada = round(corriente_filtrada, 4)
        glucosa_filtrada = self.corriente_a_glucosa(corriente_filtrada)

        if (
            glucosa_filtrada < self.cfg.glucosa_min_fisica_mg_dl
            or glucosa_filtrada > self.cfg.glucosa_max_fisica_mg_dl
        ):
            motivos.append(
                f"GLUCOSA_FUERA_DE_RANGO_FISICO ({glucosa_filtrada:.1f} mg/dL)"
            )

        if (
            self._ultima_glucosa_valida is not None
            and self._ultimo_minuto_valido is not None
        ):
            dt_min = minuto_actual - self._ultimo_minuto_valido
            if dt_min > 0:
                tasa_observada = (
                    abs(glucosa_filtrada - self._ultima_glucosa_valida) / dt_min
                )
                if tasa_observada > self.cfg.max_tasa_cambio_mg_dl_min:
                    motivos.append(
                        f"SALTO_BRUSCO ({tasa_observada:.2f} mg/dL/min > {self.cfg.max_tasa_cambio_mg_dl_min:.2f})"
                    )

        # Ruido = dispersión alrededor de la tendencia lineal (una subida real no cuenta como ruido)
        self._ventana_cruda.append((minuto_actual, glucosa_cruda))
        if len(self._ventana_cruda) >= 4:
            ruido = self._std_residual_lineal(list(self._ventana_cruda))
            if ruido > self.cfg.max_ruido_residual_mg_dl:
                motivos.append(
                    f"RUIDO_EXCESIVO_VENTANA (residuo {ruido:.1f} mg/dL > {self.cfg.max_ruido_residual_mg_dl:.1f})"
                )

        sensor_valido = len(motivos) == 0

        if sensor_valido:
            self._ultima_glucosa_valida = glucosa_filtrada
            self._ultimo_minuto_valido = minuto_actual

        return LecturaProcesadaSensor(
            corriente_cruda_na=round(corriente_na, 4),
            corriente_filtrada_na=corriente_filtrada,
            glucosa_cruda_mg_dl=glucosa_cruda,
            glucosa_filtrada_mg_dl=glucosa_filtrada,
            sensor_valido=sensor_valido,
            motivos_fallo=motivos,
        )


@dataclass
class ConfiguracionActuadorDeposito:
    capacidad_maxima_u: float = 250.0
    volumen_inicial_u: float = 200.0
    microlitros_por_unidad: float = 10.0
    unidades_por_paso: float = 0.05
    pasos_maximos_por_ciclo: int = 30
    umbral_reserva_baja_u: float = 15.0
    umbral_vacio_u: float = 0.05
    presion_oclusion_psi: float = 18.0
    autorrelleno_activo: bool = True


@dataclass
class ResultadoInfusion:
    dosis_solicitada_u: float
    dosis_administrada_u: float
    volumen_administrado_ul: float
    pasos_ejecutados: int
    volumen_restante_u: float
    volumen_restante_ul: float
    deposito_vacio: bool
    reserva_baja: bool
    oclusion_detectada: bool
    infusion_permitida: bool
    motivos_bloqueo: List[str] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)


class GestorActuadorYDeposito:
    def __init__(self, cfg: Optional[ConfiguracionActuadorDeposito] = None) -> None:
        self.cfg = cfg or ConfiguracionActuadorDeposito()
        self.volumen_restante_u: float = max(
            0.0, min(self.cfg.volumen_inicial_u, self.cfg.capacidad_maxima_u)
        )
        self.total_infundido_u: float = 0.0
        self.total_recargado_u: float = 0.0
        self.numero_recargas: int = 0
        self.oclusion_activa: bool = False

    @property
    def volumen_restante_ul(self) -> float:
        return round(self.volumen_restante_u * self.cfg.microlitros_por_unidad, 2)

    @property
    def deposito_vacio(self) -> bool:
        return self.volumen_restante_u < self.cfg.umbral_vacio_u

    @property
    def reserva_baja(self) -> bool:
        return (
            not self.deposito_vacio
            and self.volumen_restante_u <= self.cfg.umbral_reserva_baja_u
        )

    def rellenar_deposito(self, unidades_a_anadir: float) -> float:
        if unidades_a_anadir <= 0:
            raise ValueError("Las unidades a añadir deben ser mayores que 0.")
        espacio_libre_u = max(0.0, self.cfg.capacidad_maxima_u - self.volumen_restante_u)
        anadido_real_u = round(min(unidades_a_anadir, espacio_libre_u), 4)
        self.volumen_restante_u = round(self.volumen_restante_u + anadido_real_u, 4)
        self.total_recargado_u = round(self.total_recargado_u + anadido_real_u, 4)
        self.numero_recargas += 1
        return anadido_real_u

    def autorrellenar_si_necesario(self) -> float:
        if not self.cfg.autorrelleno_activo:
            return 0.0
        if self.volumen_restante_u > self.cfg.umbral_reserva_baja_u:
            return 0.0
        libre = self.cfg.capacidad_maxima_u - self.volumen_restante_u
        return self.rellenar_deposito(libre) if libre > 0 else 0.0

    def ejecutar_dosis(
        self,
        dosis_final_u: float,
        presion_linea_psi: float = 2.0,
        forzar_oclusion: bool = False,
    ) -> ResultadoInfusion:
        if dosis_final_u < 0:
            raise ValueError("`dosis_final_u` no puede ser negativa.")

        motivos_bloqueo: List[str] = []
        avisos: List[str] = []

        # La oclusión se evalúa en cada ciclo: se libera cuando la presión vuelve a la normalidad
        self.oclusion_activa = bool(
            forzar_oclusion or presion_linea_psi >= self.cfg.presion_oclusion_psi
        )

        if self.oclusion_activa:
            motivos_bloqueo.append(
                f"OCLUSION_DETECTADA (presión {presion_linea_psi:.1f} psi >= "
                f"{self.cfg.presion_oclusion_psi:.1f} psi)"
            )

        if self.deposito_vacio:
            motivos_bloqueo.append(
                f"DEPOSITO_VACIO (restante {self.volumen_restante_u:.4f} U < "
                f"{self.cfg.umbral_vacio_u:.4f} U)"
            )

        if self.reserva_baja:
            avisos.append(
                f"RESERVA_BAJA ({self.volumen_restante_u:.2f} U <= "
                f"{self.cfg.umbral_reserva_baja_u:.2f} U)"
            )

        if motivos_bloqueo:
            return ResultadoInfusion(
                dosis_solicitada_u=round(dosis_final_u, 4),
                dosis_administrada_u=0.0,
                volumen_administrado_ul=0.0,
                pasos_ejecutados=0,
                volumen_restante_u=round(self.volumen_restante_u, 4),
                volumen_restante_ul=self.volumen_restante_ul,
                deposito_vacio=self.deposito_vacio,
                reserva_baja=self.reserva_baja,
                oclusion_detectada=self.oclusion_activa,
                infusion_permitida=False,
                motivos_bloqueo=motivos_bloqueo,
                avisos=avisos,
            )

        pasos_solicitados = math.floor(
            (dosis_final_u + 1e-9) / self.cfg.unidades_por_paso
        )
        pasos_solicitados = max(
            0, min(pasos_solicitados, self.cfg.pasos_maximos_por_ciclo)
        )

        pasos_disponibles_deposito = math.floor(
            (self.volumen_restante_u + 1e-9) / self.cfg.unidades_por_paso
        )
        pasos_ejecutados = min(pasos_solicitados, pasos_disponibles_deposito)

        if pasos_ejecutados < pasos_solicitados:
            avisos.append(
                f"DOSIS_LIMITADA_POR_VOLUMEN (solicitados {pasos_solicitados}, "
                f"ejecutados {pasos_ejecutados})"
            )

        dosis_administrada_u = round(pasos_ejecutados * self.cfg.unidades_por_paso, 4)
        volumen_administrado_ul = round(
            dosis_administrada_u * self.cfg.microlitros_por_unidad, 3
        )

        self.volumen_restante_u = max(
            0.0, round(self.volumen_restante_u - dosis_administrada_u, 4)
        )
        self.total_infundido_u = round(self.total_infundido_u + dosis_administrada_u, 4)

        if self.deposito_vacio:
            avisos.append("DEPOSITO_AGOTADO_TRAS_INFUSION")

        return ResultadoInfusion(
            dosis_solicitada_u=round(dosis_final_u, 4),
            dosis_administrada_u=dosis_administrada_u,
            volumen_administrado_ul=volumen_administrado_ul,
            pasos_ejecutados=pasos_ejecutados,
            volumen_restante_u=self.volumen_restante_u,
            volumen_restante_ul=self.volumen_restante_ul,
            deposito_vacio=self.deposito_vacio,
            reserva_baja=self.reserva_baja,
            oclusion_detectada=self.oclusion_activa,
            infusion_permitida=True,
            motivos_bloqueo=[],
            avisos=avisos,
        )


@dataclass
class ConfiguracionControlador:
    glucosa_min_segura: float = 80.0
    glucosa_max_segura: float = 130.0
    glucosa_objetivo: float = 100.0
    horizonte_prediccion_min: float = 45.0
    duracion_insulina_min: float = 240.0
    factor_sensibilidad_isf: float = 40.0
    ganancia_predictiva: float = 0.65
    dosis_max_por_ciclo_u: float = 1.5
    iob_max_seguro_u: float = 4.0
    paso_minimo_u: float = 0.05
    pico_insulina_min: float = 50.0           # pico de acción (perfil triangular, igual en controlador y planta)
    ratio_carbohidratos_g_por_u: float = 12.0  # CR: gramos de carbohidrato cubiertos por 1 U
    peso_tendencia: float = 0.2                # peso de la extrapolación de tendencia en la predicción
    factor_iob_prediccion: float = 1.0         # fracción del efecto del IOB que se descuenta (antes 0.5)


@dataclass
class ConfiguracionSimulacion:
    duracion_total_min: int = 360
    paso_min: int = 5
    glucosa_inicial_mg_dl: float = 102.0
    ratio_absorcion_glucosa: float = 3.2
    tasa_aclaramiento_basal: float = 0.008
    glucosa_basal_equilibrio: float = 98.0
    retraso_accion_insulina_min: int = 0
    anticipacion_bolo_min: int = 25
    factor_efecto_insulina_planta: float = 1.0
    semilla_aleatoria: int = 42
    ciclos_fallo_sensor: List[int] = field(default_factory=lambda: [24])
    ciclos_oclusion: List[int] = field(default_factory=lambda: [15, 16])
    presion_base_psi: float = 2.5
    presion_oclusion_simulada_psi: float = 22.0
    ruta_log_jsonl: str = "simulacion_6h_completo_log.jsonl"


@dataclass
class EstadoPaciente:
    glucosa_actual_mg_dl: float
    tendencia_mg_dl_por_min: float
    historial_dosis: List[DosisHistorial] = field(default_factory=list)
    sensor_valido: bool = True
    ciclo: int = 0
    minuto_simulacion: int = 0
    carbohidratos_a_bordo_g: float = 0.0
    bolo_comida_pendiente_u: float = 0.0


@dataclass
class RegistroCiclo:
    timestamp_simulado_utc: str
    minuto_simulacion: int
    ciclo: int
    carbohidratos_absorbidos_g_paso: float
    glucosa_real_mg_dl: float
    corriente_cruda_na: float
    corriente_filtrada_na: float
    glucosa_filtrada_mg_dl: float
    sensor_valido: bool
    fallos_sensor: List[str]
    estado_control: str
    glucosa_actual_mg_dl: float
    glucosa_predicha_mg_dl: float
    tendencia_mg_dl_por_min: float
    iob_actual_u: float
    dosis_propuesta_u: float
    dosis_final_u: float
    dosis_administrada_u: float
    pasos_ejecutados: int
    volumen_restante_u: float
    recarga_u: float
    cob_g: float
    bolo_comida_u: float
    bolo_pendiente_u: float
    oclusion_detectada: bool
    deposito_vacio: bool
    bloqueado: bool
    motivo_decision: str
    alarmas: List[Dict[str, str]]

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def fraccion_accion_acumulada(t_min: float, duracion_min: float, pico_min: float) -> float:
    """Fracción del efecto total de una dosis ya ejercido a los t_min (perfil triangular)."""
    x = max(0.0, min(duracion_min, t_min))
    if x <= pico_min:
        return (x * x) / (pico_min * duracion_min)
    resto = duracion_min - x
    return 1.0 - (resto * resto) / (duracion_min * (duracion_min - pico_min))


def calcular_iob(
    historial: List[DosisHistorial], duracion_total_min: float, pico_min: float = 50.0
) -> float:
    iob_total = 0.0
    for item in historial:
        if 0.0 <= item.minutos_atras < duracion_total_min:
            restante = 1.0 - fraccion_accion_acumulada(
                item.minutos_atras, duracion_total_min, pico_min
            )
            iob_total += item.unidades * restante
    return round(iob_total, 4)


def predecir_glucosa(
    estado: EstadoPaciente, cfg: ConfiguracionControlador, iob_actual: float
) -> float:
    """Glucosa 'eventual': tendencia + carbohidratos a bordo - insulina pendiente (IOB + bolo por entregar)."""
    pendiente_acotada = max(-4.0, min(4.0, estado.tendencia_mg_dl_por_min))
    proyeccion_tendencia = estado.glucosa_actual_mg_dl + (
        pendiente_acotada * cfg.horizonte_prediccion_min * cfg.peso_tendencia
    )
    efecto_cob = estado.carbohidratos_a_bordo_g * (
        cfg.factor_sensibilidad_isf / cfg.ratio_carbohidratos_g_por_u
    )
    insulina_pendiente = iob_actual + estado.bolo_comida_pendiente_u
    efecto_iob = insulina_pendiente * cfg.factor_sensibilidad_isf * cfg.factor_iob_prediccion
    return round(proyeccion_tendencia + efecto_cob - efecto_iob, 2)


def estimar_tendencia_desde_serie(
    muestras: List[Tuple[float, float]], ventana_min: float = 15.0
) -> float:
    if len(muestras) < 2:
        return 0.0
    min_final, g_final = muestras[-1]
    candidatos = [
        (t, g) for (t, g) in muestras if (min_final - t) <= ventana_min and t < min_final
    ]
    if not candidatos:
        candidatos = [muestras[-2]]
    t_ini, g_ini = candidatos[0]
    dt = min_final - t_ini
    if dt <= 0:
        return 0.0
    return round((g_final - g_ini) / dt, 3)


def generar_corriente_planta_na(
    glucosa_real_mg_dl: float,
    cfg_sensor: ConfiguracionSensor,
    rng: random.Random,
    forzar_saturacion: bool = False,
) -> float:
    if forzar_saturacion:
        return cfg_sensor.corriente_max_valida_na + 35.0
    corriente_ideal = (
        cfg_sensor.corriente_basal_na
        + cfg_sensor.sensibilidad_na_por_mg_dl * glucosa_real_mg_dl
    )
    return corriente_ideal + rng.gauss(0.0, cfg_sensor.ruido_corriente_sigma_na)


def carbohidratos_absorbidos_en_paso(
    comida: EventoComida, t_inicio: float, t_fin: float
) -> float:
    fin_comida = comida.minuto_inicio + comida.duracion_absorcion_min
    a = max(t_inicio, comida.minuto_inicio)
    b = min(t_fin, fin_comida)
    if b <= a:
        return 0.0
    dur = comida.duracion_absorcion_min
    mitad = dur / 2.0

    def acumulada(t: float) -> float:
        x = max(0.0, min(dur, t - comida.minuto_inicio))
        if x <= mitad:
            frac = (x * x) / (mitad * dur)
        else:
            restante = dur - x
            frac = 1.0 - (restante * restante) / (mitad * dur)
        return comida.gramos_carbohidratos * frac

    return max(0.0, acumulada(b) - acumulada(a))


def calcular_dosis_controlador(
    estado: EstadoPaciente,
    cfg: ConfiguracionControlador,
    alarmas: List[Alarma],
) -> Tuple[float, float, float, float, EstadoControl, bool, str, float]:
    """Devuelve (glucosa_predicha, iob, dosis_propuesta, dosis_final, estado_control, bloqueado, motivo).
    `bloqueado` solo es True cuando la dosis se anula; los recortes de dosis no son bloqueos."""
    if not estado.sensor_valido or estado.glucosa_actual_mg_dl <= 0:
        alarmas.append(
            Alarma(
                codigo="ERR_SENSOR_INVALIDO",
                severidad=SeveridadAlarma.CRIT,
                mensaje="Sensor marcado como no válido o lectura fuera de rango.",
            )
        )
        return (
            -1.0,
            calcular_iob(estado.historial_dosis, cfg.duracion_insulina_min, cfg.pico_insulina_min),
            0.0,
            0.0,
            EstadoControl.FALLO_SENSOR,
            True,
            "Infusión bloqueada por fallo de sensor.",
            0.0,
        )

    iob_actual = calcular_iob(estado.historial_dosis, cfg.duracion_insulina_min, cfg.pico_insulina_min)
    glucosa_predicha = predecir_glucosa(estado, cfg, iob_actual)

    exceso_predicho = max(0.0, glucosa_predicha - cfg.glucosa_objetivo)
    dosis_teorica = (exceso_predicho / cfg.factor_sensibilidad_isf) * cfg.ganancia_predictiva
    dosis_propuesta = max(
        0.0, round(math.floor(dosis_teorica / cfg.paso_minimo_u) * cfg.paso_minimo_u, 4)
    )

    if estado.glucosa_actual_mg_dl < cfg.glucosa_min_segura:
        alarmas.append(
            Alarma(
                codigo="HIPO_ACTUAL",
                severidad=SeveridadAlarma.CRIT,
                mensaje=f"Glucosa filtrada ({estado.glucosa_actual_mg_dl:.1f} mg/dL) bajo {cfg.glucosa_min_segura} mg/dL.",
            )
        )
    elif estado.glucosa_actual_mg_dl > cfg.glucosa_max_segura:
        alarmas.append(
            Alarma(
                codigo="HIPER_BANDA_ALTA",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"Glucosa filtrada ({estado.glucosa_actual_mg_dl:.1f} mg/dL) sobre {cfg.glucosa_max_segura} mg/dL.",
            )
        )

    if glucosa_predicha < cfg.glucosa_min_segura:
        alarmas.append(
            Alarma(
                codigo="PRED_HIPO",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"Glucosa predicha ({glucosa_predicha:.1f} mg/dL) bajo {cfg.glucosa_min_segura} mg/dL.",
            )
        )
    elif glucosa_predicha > cfg.glucosa_max_segura:
        alarmas.append(
            Alarma(
                codigo="PRED_SUPERIOR_130",
                severidad=SeveridadAlarma.INFO,
                mensaje=f"Glucosa predicha ({glucosa_predicha:.1f} mg/dL) supera {cfg.glucosa_max_segura} mg/dL.",
            )
        )

    dosis_final = dosis_propuesta
    bloqueado = False
    estado_control = EstadoControl.ACTIVO
    motivos: List[str] = []

    margen_hipo = cfg.glucosa_min_segura + 5.0
    if estado.glucosa_actual_mg_dl < margen_hipo:
        dosis_final = 0.0
        bloqueado = True
        estado_control = EstadoControl.SUSPENDIDO_SEGURIDAD
        alarmas.append(
            Alarma(
                codigo="BLOQUEO_ZONA_BAJA",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"Glucosa ({estado.glucosa_actual_mg_dl:.1f} mg/dL) bajo umbral de {margen_hipo} mg/dL.",
            )
        )
        motivos.append("Glucosa cercana/bajo límite inferior.")

    elif glucosa_predicha < cfg.glucosa_min_segura:
        dosis_final = 0.0
        bloqueado = True
        estado_control = EstadoControl.SUSPENDIDO_SEGURIDAD
        motivos.append("Proyección por debajo de 80 mg/dL.")

    elif estado.tendencia_mg_dl_por_min < -1.0:
        dosis_final = 0.0
        bloqueado = True
        estado_control = EstadoControl.SUSPENDIDO_SEGURIDAD
        alarmas.append(
            Alarma(
                codigo="CAIDA_RAPIDA",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"Descenso rápido de {estado.tendencia_mg_dl_por_min:.2f} mg/dL/min.",
            )
        )
        motivos.append("Tendencia descendente rápida.")

    if not bloqueado and iob_actual >= cfg.iob_max_seguro_u:
        dosis_final = 0.0
        bloqueado = True
        estado_control = EstadoControl.SUSPENDIDO_SEGURIDAD
        alarmas.append(
            Alarma(
                codigo="IOB_MAX_ALCANZADO",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"IOB actual ({iob_actual:.2f} U) alcanzó el tope de {cfg.iob_max_seguro_u} U.",
            )
        )
        motivos.append("IOB en límite máximo.")
    elif not bloqueado and (iob_actual + dosis_final) > cfg.iob_max_seguro_u:
        permitido = max(0.0, cfg.iob_max_seguro_u - iob_actual)
        dosis_final = round(math.floor(permitido / cfg.paso_minimo_u) * cfg.paso_minimo_u, 4)
        alarmas.append(
            Alarma(
                codigo="DOSIS_RECORTADA_IOB",
                severidad=SeveridadAlarma.INFO,
                mensaje=f"Dosis recortada de {dosis_propuesta} U a {dosis_final} U por tope de IOB.",
            )
        )
        motivos.append("Recorte por límite de IOB.")

    if not bloqueado and dosis_final > cfg.dosis_max_por_ciclo_u:
        dosis_final = cfg.dosis_max_por_ciclo_u
        alarmas.append(
            Alarma(
                codigo="DOSIS_RECORTADA_CICLO",
                severidad=SeveridadAlarma.WARN,
                mensaje=f"Dosis recortada al máximo por ciclo ({cfg.dosis_max_por_ciclo_u} U).",
            )
        )
        motivos.append("Recorte por máximo por ciclo.")

    if (
        not bloqueado
        and estado.glucosa_actual_mg_dl <= cfg.glucosa_max_segura
        and estado.tendencia_mg_dl_por_min <= 0.5
        and dosis_final > 0.15
    ):
        dosis_final = 0.15
        motivos.append("Modo conservador dentro de banda 80-130 mg/dL.")

    # Bolo de comida anunciada: tiene prioridad y su propio límite (no le afecta el modo conservador)
    bolo_comida = 0.0
    if not bloqueado and estado.bolo_comida_pendiente_u > 0:
        margen_iob = cfg.iob_max_seguro_u - iob_actual - dosis_final
        margen_ciclo = cfg.dosis_max_por_ciclo_u - dosis_final
        permitido = max(0.0, min(estado.bolo_comida_pendiente_u, margen_iob, margen_ciclo))
        bolo_comida = round(
            math.floor((permitido + 1e-9) / cfg.paso_minimo_u) * cfg.paso_minimo_u, 4
        )
        if bolo_comida > 0:
            dosis_final = round(dosis_final + bolo_comida, 4)
            motivos.append(f"Bolo de comida {bolo_comida:.2f} U.")

    if not motivos:
        motivos.append("Dosis aprobada por controlador.")

    return (
        glucosa_predicha,
        iob_actual,
        dosis_propuesta,
        dosis_final,
        estado_control,
        bloqueado,
        " ".join(motivos),
        bolo_comida,
    )


def simular_6_horas(cfg_ctrl, cfg_sim, cfg_sensor, cfg_actuador, comidas):
    rng = random.Random(cfg_sim.semilla_aleatoria)
    procesador_sensor = ProcesadorSensorGlucosa(cfg_sensor)
    gestor_actuador = GestorActuadorYDeposito(cfg_actuador)

    inicio_utc = datetime(2026, 11, 24, 8, 0, 0, tzinfo=timezone.utc)
    glucosa_real = cfg_sim.glucosa_inicial_mg_dl
    serie_glucosa_valida = []
    historial_dosis = []
    cola_insulina_retardada = []
    anunciadas = set()
    bolo_pendiente_u = 0.0
    registros = []

    total_ciclos = cfg_sim.duracion_total_min // cfg_sim.paso_min
    fallos_sensor_set = set(cfg_sim.ciclos_fallo_sensor)
    oclusiones_set = set(cfg_sim.ciclos_oclusion)

    for ciclo in range(1, total_ciclos + 1):
        t_prev = (ciclo - 1) * cfg_sim.paso_min
        t_act = ciclo * cfg_sim.paso_min
        alarmas = []

        corriente_na = generar_corriente_planta_na(
            glucosa_real_mg_dl=glucosa_real,
            cfg_sensor=cfg_sensor,
            rng=rng,
            forzar_saturacion=(ciclo in fallos_sensor_set),
        )
        lectura = procesador_sensor.procesar_muestra(corriente_na, float(t_act))

        if lectura.sensor_valido:
            serie_glucosa_valida.append((float(t_act), lectura.glucosa_filtrada_mg_dl))
            glucosa_para_control = lectura.glucosa_filtrada_mg_dl
            tendencia = estimar_tendencia_desde_serie(serie_glucosa_valida)
        else:
            glucosa_para_control = 0.0
            tendencia = 0.0

        for i_c, c in enumerate(comidas):
            if i_c not in anunciadas and t_act >= c.minuto_inicio - cfg_sim.anticipacion_bolo_min:
                anunciadas.add(i_c)
                bolo = math.floor(
                    (c.gramos_carbohidratos / c.factor_carbohidratos_cr) / cfg_ctrl.paso_minimo_u + 1e-9
                ) * cfg_ctrl.paso_minimo_u
                bolo_pendiente_u = round(bolo_pendiente_u + bolo, 4)
        cob = sum(
            max(0.0, c.gramos_carbohidratos - carbohidratos_absorbidos_en_paso(c, 0.0, float(t_act)))
            for i_c, c in enumerate(comidas) if i_c in anunciadas
        )

        estado = EstadoPaciente(
            glucosa_actual_mg_dl=glucosa_para_control,
            tendencia_mg_dl_por_min=tendencia,
            historial_dosis=historial_dosis,
            sensor_valido=lectura.sensor_valido,
            ciclo=ciclo,
            minuto_simulacion=t_act,
            carbohidratos_a_bordo_g=cob,
            bolo_comida_pendiente_u=bolo_pendiente_u,
        )

        (
            glucosa_predicha,
            iob_actual,
            dosis_propuesta,
            dosis_final,
            estado_control,
            bloqueado,
            motivo_ctrl,
            bolo_comida_u,
        ) = calcular_dosis_controlador(estado, cfg_ctrl, alarmas)

        recarga_u = gestor_actuador.autorrellenar_si_necesario()
        if recarga_u > 0:
            alarmas.append(
                Alarma(
                    codigo="DEPOSITO_AUTORRELLENADO",
                    severidad=SeveridadAlarma.INFO,
                    mensaje=f"Autorrelleno de {recarga_u:.2f} U (reserva <= {cfg_actuador.umbral_reserva_baja_u:.1f} U).",
                )
            )

        forzar_ocl = ciclo in oclusiones_set
        presion_psi = (
            cfg_sim.presion_oclusion_simulada_psi if forzar_ocl else cfg_sim.presion_base_psi
        )
        res_infusion = gestor_actuador.ejecutar_dosis(
            dosis_final_u=dosis_final,
            presion_linea_psi=presion_psi,
            forzar_oclusion=forzar_ocl,
        )

        bolo_entregado = min(bolo_comida_u, res_infusion.dosis_administrada_u)
        bolo_pendiente_u = round(max(0.0, bolo_pendiente_u - bolo_entregado), 4)

        motivos_totales = [motivo_ctrl]

        if res_infusion.oclusion_detectada:
            alarmas.append(Alarma("OCLUSION_CANULA", SeveridadAlarma.CRIT,
                "Oclusión detectada en la línea/cánula; infusión bloqueada."))
            bloqueado = True
            if estado_control == EstadoControl.ACTIVO:
                estado_control = EstadoControl.BLOQUEO_ACTUADOR
            motivos_totales.append("Bloqueado por oclusión.")

        if res_infusion.deposito_vacio:
            alarmas.append(Alarma("DEPOSITO_INSULINA_VACIO", SeveridadAlarma.CRIT,
                f"Depósito vacío ({res_infusion.volumen_restante_u:.4f} U); requiere autorrelleno."))
            bloqueado = True
            if estado_control == EstadoControl.ACTIVO:
                estado_control = EstadoControl.BLOQUEO_ACTUADOR
            motivos_totales.append("Bloqueado por depósito vacío.")

        for aviso in res_infusion.avisos:
            if aviso.startswith("RESERVA_BAJA"):
                alarmas.append(Alarma("RESERVA_DEPOSITO_BAJA", SeveridadAlarma.WARN, aviso))

        ts_iso = (inicio_utc + timedelta(minutes=t_act)).isoformat()
        carbos_paso = sum(carbohidratos_absorbidos_en_paso(c, t_prev, t_act) for c in comidas)

        registro = RegistroCiclo(
            timestamp_simulado_utc=ts_iso,
            minuto_simulacion=t_act,
            ciclo=ciclo,
            carbohidratos_absorbidos_g_paso=round(carbos_paso, 3),
            glucosa_real_mg_dl=round(glucosa_real, 2),
            corriente_cruda_na=lectura.corriente_cruda_na,
            corriente_filtrada_na=lectura.corriente_filtrada_na,
            glucosa_filtrada_mg_dl=lectura.glucosa_filtrada_mg_dl,
            sensor_valido=lectura.sensor_valido,
            fallos_sensor=lectura.motivos_fallo,
            estado_control=estado_control.value,
            glucosa_actual_mg_dl=round(estado.glucosa_actual_mg_dl, 2),
            glucosa_predicha_mg_dl=glucosa_predicha,
            tendencia_mg_dl_por_min=round(estado.tendencia_mg_dl_por_min, 3),
            iob_actual_u=iob_actual,
            dosis_propuesta_u=dosis_propuesta,
            dosis_final_u=dosis_final,
            dosis_administrada_u=res_infusion.dosis_administrada_u,
            pasos_ejecutados=res_infusion.pasos_ejecutados,
            volumen_restante_u=res_infusion.volumen_restante_u,
            recarga_u=recarga_u,
            cob_g=round(cob, 2),
            bolo_comida_u=round(bolo_entregado, 4),
            bolo_pendiente_u=bolo_pendiente_u,
            oclusion_detectada=res_infusion.oclusion_detectada,
            deposito_vacio=res_infusion.deposito_vacio,
            bloqueado=bloqueado,
            motivo_decision=" ".join(motivos_totales),
            alarmas=[asdict(a) for a in alarmas],
        )
        registros.append(registro)

        for item in historial_dosis:
            item.minutos_atras += cfg_sim.paso_min
        historial_dosis = [d for d in historial_dosis if d.minutos_atras < cfg_ctrl.duracion_insulina_min]

        dosis_efectiva_u = res_infusion.dosis_administrada_u
        if dosis_efectiva_u > 0:
            # edad = paso_min: en el ciclo siguiente ya han pasado 5 min desde la infusión
            historial_dosis.append(DosisHistorial(minutos_atras=float(cfg_sim.paso_min), unidades=dosis_efectiva_u))
            cola_insulina_retardada.append((t_act + cfg_sim.retraso_accion_insulina_min, dosis_efectiva_u))

        # Efecto de la insulina en el intervalo [t_act, t_act+paso], con el MISMO perfil que usa el IOB
        dur, pico = cfg_ctrl.duracion_insulina_min, cfg_ctrl.pico_insulina_min
        efecto_glucosa_insulina = 0.0
        for (t0, u) in cola_insulina_retardada:
            f_ini = fraccion_accion_acumulada(t_act - t0, dur, pico)
            f_fin = fraccion_accion_acumulada(t_act + cfg_sim.paso_min - t0, dur, pico)
            efecto_glucosa_insulina += u * cfg_ctrl.factor_sensibilidad_isf * cfg_sim.factor_efecto_insulina_planta * (f_fin - f_ini)
        cola_insulina_retardada = [(t0, u) for (t0, u) in cola_insulina_retardada if t_act + cfg_sim.paso_min < t0 + dur]
        efecto_comidas = carbos_paso * cfg_sim.ratio_absorcion_glucosa
        retorno_basal = (cfg_sim.glucosa_basal_equilibrio - glucosa_real) * cfg_sim.tasa_aclaramiento_basal * cfg_sim.paso_min

        glucosa_real = max(45.0, round(glucosa_real + efecto_comidas - efecto_glucosa_insulina + retorno_basal, 2))

    with open(cfg_sim.ruta_log_jsonl, "w", encoding="utf-8") as f:
        for reg in registros:
            f.write(reg.to_json() + "\n")
    return registros


if __name__ == "__main__":
    cfg_ctrl = ConfiguracionControlador()
    cfg_sensor = ConfiguracionSensor()
    cfg_actuador = ConfiguracionActuadorDeposito(capacidad_maxima_u=250.0, volumen_inicial_u=16.0, unidades_por_paso=0.05)
    cfg_sim = ConfiguracionSimulacion(ruta_log_jsonl="simulacion_6h_corregida_log.jsonl", ciclos_fallo_sensor=[24], ciclos_oclusion=[40, 41])
    comidas_dia = [
        EventoComida(minuto_inicio=30, gramos_carbohidratos=25.0, duracion_absorcion_min=75.0),
        EventoComida(minuto_inicio=210, gramos_carbohidratos=18.0, duracion_absorcion_min=60.0),
    ]
    logs = simular_6_horas(cfg_ctrl, cfg_sim, cfg_sensor, cfg_actuador, comidas_dia)
    total_pasos = sum(r.pasos_ejecutados for r in logs)
    ciclos_ocl = sum(1 for r in logs if r.oclusion_detectada)
    ciclos_vacio = sum(1 for r in logs if r.deposito_vacio)
    vol_final = logs[-1].volumen_restante_u if logs else 0.0
    print(f"Log guardado en: {cfg_sim.ruta_log_jsonl} ({len(logs)} ciclos)")
    print(f"Pasos totales ejecutados: {total_pasos} | Volumen final restante: {vol_final:.2f} U")
    print(f"Ciclos con oclusión: {ciclos_ocl} | Ciclos con depósito vacío: {ciclos_vacio}")
    g_real = [r.glucosa_real_mg_dl for r in logs]
    en_rango = sum(80.0 <= g <= 130.0 for g in g_real)
    print(f"Glucosa real: mín {min(g_real):.1f} | máx {max(g_real):.1f} mg/dL | ciclos en 80-130: {en_rango}/{len(g_real)}")
    print(f"Recargado: {sum(r.recarga_u for r in logs):.2f} U | Ciclos con sensor inválido: {sum(1 for r in logs if not r.sensor_valido)}")
