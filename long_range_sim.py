import numpy as np
import math
import random
import logging
import datetime

# ===================================================================================
# CONSTANTES FÍSICAS
# ===================================================================================

# --- Long Range (AU) ---
G_AU = 2.959e-4
AU_TO_M = 1.496e+11
DAY_TO_S = 86400
SOLAR_MASS_TO_KG = 1.989e30

# --- Short Range (SI) ---
G_SHORT_RANGE = 6.67430e-11
MASSA_TERRA_KG = 5.972e24
RAIO_TERRA_M = 6.371e6
OMEGA_TERRA = 7.2921159e-5

CAMADAS_ATMOSFERA = {
    'Exosfera': 600000, 'Termosfera': 85000, 'Mesosfera': 50000,
    'Estratosfera': 12000, 'Troposfera': 0
}

# ===================================================================================
# CLASSES
# ===================================================================================

class Body:
    def __init__(self, name, mass, pos_au, vel_au_day, is_planet=True):
        self.name = name
        self.mass = mass
        self.pos = pos_au
        self.vel = vel_au_day
        self.is_planet = is_planet

# ===================================================================================
# SIMULAÇÃO DE CURTA DISTÂNCIA (SHORT RANGE)
# ===================================================================================

def simular_impacto_proximo(posicao_inicial_vetor, velocidade_inicial_vetor, massa_meteoro=1.0e12, dt=0.1):
    """
    Simula a trajetória final de um meteoro perto da Terra, em alta precisão.
    """
    posicao = np.array(posicao_inicial_vetor, dtype=float)
    velocidade = np.array(velocidade_inicial_vetor, dtype=float)
    
    tempo_atual = 0.0
    trajetoria_pontos = []
    houve_colisao = False
    eventos_chave = []
    camadas_ja_cruzadas = set()

    while True:
        distancia_ao_centro = np.linalg.norm(posicao)
        altitude_atual = distancia_ao_centro - RAIO_TERRA_M
        
        trajetoria_pontos.append({"t": tempo_atual, "x": posicao[0], "y": posicao[1], "z": posicao[2]})

        for nome_camada, altitude_camada in CAMADAS_ATMOSFERA.items():
            if altitude_atual <= altitude_camada and nome_camada not in camadas_ja_cruzadas:
                eventos_chave.append({"time": tempo_atual, "event": f"Entrada na {nome_camada}"})
                camadas_ja_cruzadas.add(nome_camada)

        if distancia_ao_centro <= RAIO_TERRA_M:
            houve_colisao = True
            break
        
        if tempo_atual > 100000:
            print("Python (Short-Range): Simulação excedeu o tempo máximo.")
            break

        aceleracao = -G_SHORT_RANGE * MASSA_TERRA_KG * posicao / (distancia_ao_centro**3)
        velocidade += aceleracao * dt
        posicao += velocidade * dt
        tempo_atual += dt
    
    if not houve_colisao:
        return None

    ponto_impacto_inercial = posicao
    velocidade_final_escalar = np.linalg.norm(velocidade)
    energia_cinetica = 0.5 * massa_meteoro * (velocidade_final_escalar**2)

    angulo_rotacao = OMEGA_TERRA * tempo_atual
    cos_a = math.cos(-angulo_rotacao)
    sin_a = math.sin(-angulo_rotacao)
    x_inercial, y_inercial, z_inercial = ponto_impacto_inercial
    
    x_rotacionado = x_inercial * cos_a - y_inercial * sin_a
    y_rotacionado = x_inercial * sin_a + y_inercial * cos_a
    
    valor_para_asin = z_inercial / RAIO_TERRA_M
    valor_limitado = max(-1.0, min(1.0, valor_para_asin))
    
    lat = math.degrees(math.asin(valor_limitado))
    lon = math.degrees(math.atan2(y_rotacionado, x_rotacionado))

    resultado = {
        "total_duration_sec": tempo_atual,
        "dt": dt,
        "key_events": eventos_chave,
        "trajectory_points": trajetoria_pontos,
        "simulation_parameters": {
            "initial_position": posicao_inicial_vetor,
            "initial_velocity": velocidade_inicial_vetor,
            "meteor_mass_kg": massa_meteoro
        },
        "impact_data": {
            "collided": houve_colisao,
            "flight_time_sec": tempo_atual,
            "impact_velocity_mps": velocidade_final_escalar,
            "kinetic_energy_joules": energia_cinetica,
            "impact_location": {
                "latitude": lat,
                "longitude": lon
            }
        }
    }
    
    return resultado

# ===================================================================================
# SIMULAÇÃO DE LONGA DISTÂNCIA (LONG RANGE)
# ===================================================================================

def solve_for_neo_velocity(start_pos, target_pos, time_to_impact, sun, planets, G):
    """
    Solucionador iterativo para encontrar a velocidade inicial necessária do NEO.
    """
    dt = 7.0
    num_steps = int(time_to_impact / dt)
    v_guess = (target_pos - start_pos) / time_to_impact

    logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    logger = logging.getLogger(__name__)
    logger.info("Iniciando solução iterativa para velocidade do NEO...")

    # Pré-calcula as trajetórias dos planetas
    planet_trajectories = []
    for p in planets:
        logger.info(f"Calculando trajetória para o planeta: {p.name}")
        path = []
        pos = np.copy(p.pos)
        vel = np.copy(p.vel)
        for _ in range(num_steps):
            path.append(pos.copy())
            r_vec_sun = sun.pos - pos
            r_mag_sun = np.linalg.norm(r_vec_sun)
            accel = np.array([0.0, 0.0])
            if r_mag_sun > 0:
                accel = G * sun.mass * r_vec_sun / r_mag_sun**3
            vel += accel * dt
            pos += vel * dt
        planet_trajectories.append(path)

    # Itera para encontrar a melhor velocidade inicial para o NEO
    for _ in range(15):
        logger.info(f"Iteração de ajuste de velocidade, chute atual: {v_guess}, velocidade alvo: {np.linalg.norm(v_guess)} AU/dia")
        neo_pos = np.copy(start_pos)
        neo_vel = np.copy(v_guess)
        
        for step in range(num_steps):
            total_accel = np.array([0.0, 0.0])
            
            r_vec_sun = sun.pos - neo_pos
            r_mag_sun = np.linalg.norm(r_vec_sun)
            if r_mag_sun > 0:
                total_accel += G * sun.mass * r_vec_sun / r_mag_sun**3
            
            for i, p in enumerate(planets):
                planet_pos = planet_trajectories[i][step]
                r_vec_p = planet_pos - neo_pos
                r_mag_p = np.linalg.norm(r_vec_p)
                if r_mag_p > 0:
                    total_accel += G * p.mass * r_vec_p / r_mag_p**3

            neo_vel += total_accel * dt
            neo_pos += neo_vel * dt
            
        error_pos = target_pos - neo_pos
        correction_vel = (error_pos / time_to_impact) * 0.5 
        v_guess += correction_vel

    return v_guess

def run_backend_simulation(selected_neo_proxy, progress_callback=None):
    """
    Executa a simulação de física sem visualização e exporta os dados.
    """
    selected_neo = selected_neo_proxy

    print(f"\nPython: Iniciando simulação para: {selected_neo['name']}")
    
    # --- Configurar Corpos Celestes ---
    sun = Body("Sun", 1.0, np.array([0.0, 0.0]), np.array([0.0, 0.0]))
    planets = []
    planets_data = [
        ("Mercury", 1.65e-7, 4), ("Venus", 2.45e-6, 7), ("Earth", 3.00e-6, 10),
        ("Mars", 3.20e-7, 13), ("Jupiter", 9.55e-4, 16), ("Saturn", 2.86e-4, 20),
        ("Uranus", 4.37e-5, 24), ("Neptune", 5.15e-5, 28)
    ]
    for name, mass, dist in planets_data:
        vel_mag = np.sqrt(G_AU * sun.mass / dist)
        pos = np.array([dist, 0.0])
        vel = np.array([0.0, vel_mag])
        planets.append(Body(name, mass, pos, vel))

    # --- Calcular Parâmetros do NEO ---
    neo_api_data = selected_neo['estimated_diameter']['meters']
    avg_diameter_m = (neo_api_data['estimated_diameter_min'] + neo_api_data['estimated_diameter_max']) / 2.0
    neo_mass_kg = (4/3) * np.pi * (avg_diameter_m / 2.0)**3 * 2000
    neo_mass_solar = neo_mass_kg / SOLAR_MASS_TO_KG
    
    approach_data = selected_neo['close_approach_data'][0]
    neo_speed_au_day = float(approach_data['relative_velocity']['kilometers_per_second']) * (DAY_TO_S / AU_TO_M)
    time_to_impact_days = random.uniform(500, 1000)

    if progress_callback: progress_callback(5)

    # --- Prever Posição da Terra ---
    earth_initial = planets[2]
    pos_earth = np.copy(earth_initial.pos)
    vel_earth = np.copy(earth_initial.vel)
    dt_sim = 7.0
    num_steps_pred = int(time_to_impact_days / dt_sim)
    for _ in range(num_steps_pred):
        r_vec = sun.pos - pos_earth
        r_mag = np.linalg.norm(r_vec)
        accel = G_AU * sun.mass * r_vec / r_mag**3
        vel_earth += accel * dt_sim
        pos_earth += vel_earth * dt_sim
    target_pos = pos_earth
    
    if progress_callback: progress_callback(10)
    
    # --- Encontrar Posição Inicial do NEO ---
    best_start_pos, best_velocity, min_speed_diff = None, None, float('inf')
    spawn_radius = 40.0
    for i in range(40):
        angle = (2 * np.pi / 40) * i
        start_pos_guess = np.array([spawn_radius * np.cos(angle), spawn_radius * np.sin(angle)])
        required_velocity = solve_for_neo_velocity(start_pos_guess, target_pos, time_to_impact_days, sun, planets, G_AU)
        required_speed = np.linalg.norm(required_velocity)
        speed_diff = abs(required_speed - neo_speed_au_day)
        if speed_diff < min_speed_diff:
            min_speed_diff = speed_diff
            best_start_pos = start_pos_guess
            best_velocity = required_velocity
    
    if progress_callback: progress_callback(30)
    
    # --- Executar a Simulação Principal ---
    neo = Body(selected_neo['name'], neo_mass_solar, best_start_pos, best_velocity, is_planet=False)
    all_bodies = [sun] + planets + [neo]
    
    trajectories = {body.name: [] for body in all_bodies}
    min_dist_sq = float('inf')
    handoff_state = {}

    logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    logger = logging.getLogger(__name__)
    
    print("Python: Executando simulação de trajetória...")
    total_steps = num_steps_pred + 2000
    
    for step in range(total_steps):
        time_days = step * dt_sim

        # Callback de progresso
        if progress_callback is not None and step % 50 == 0:
            progress_percent = 30 + (step / total_steps) * 60
            progress_callback(progress_percent)

        # Move todos os corpos
        for body in all_bodies:
            accel = np.array([0.0, 0.0])
            r_vec_sun = sun.pos - body.pos
            r_mag_sq_sun = np.sum(r_vec_sun**2)
            if r_mag_sq_sun > 0:
                accel += G_AU * sun.mass * r_vec_sun / (r_mag_sq_sun**1.5)

            if not body.is_planet:
                for p in planets:
                    r_vec_p = p.pos - body.pos
                    r_mag_sq_p = np.sum(r_vec_p**2)
                    if r_mag_sq_p > 0:
                         accel += G_AU * p.mass * r_vec_p / (r_mag_sq_p**1.5)

            body.vel += accel * dt_sim
            body.pos += body.vel * dt_sim

            trajectories[body.name].append({
                "time_days": time_days,
                "pos_au": body.pos.tolist(),
                "vel_au_day": body.vel.tolist()
            })

        # Verifica handoff
        earth_pos_now = planets[2].pos
        neo_pos_now = neo.pos
        dist_sq = np.sum((neo_pos_now - earth_pos_now)**2)
        
        if dist_sq < min_dist_sq:
            min_dist_sq = dist_sq
            handoff_state = {
                "time_days": time_days,
                "neo_pos_au": neo_pos_now.tolist(), "neo_vel_au_day": neo.vel.tolist(),
                "earth_pos_au": earth_pos_now.tolist(), "earth_vel_au_day": planets[2].vel.tolist()
            }

    if progress_callback: progress_callback(90)
    
    print("Python: Simulação concluída. Calculando outputs para o frontend.")
    
    # --- Preparar dados para short range ---
    pos_neo_m = np.array(handoff_state["neo_pos_au"]) * AU_TO_M
    vel_neo_ms = np.array(handoff_state["neo_vel_au_day"]) * AU_TO_M / DAY_TO_S
    pos_earth_m = np.array(handoff_state["earth_pos_au"]) * AU_TO_M
    vel_earth_ms = np.array(handoff_state["earth_vel_au_day"]) * AU_TO_M / DAY_TO_S

    posicao_inicial_vetor = (pos_neo_m - pos_earth_m).tolist() + [0.0]
    velocidade_inicial_vetor = (vel_neo_ms - vel_earth_ms).tolist() + [0.0]

    print("Python: Executando simulação de curta distância...")
    short_range_result = simular_impacto_proximo(posicao_inicial_vetor, velocidade_inicial_vetor, neo_mass_kg)
    
    if progress_callback: progress_callback(100)

    if short_range_result is None:
        print("Python: Simulação de curta distância não resultou em impacto.")
        return None

    print(f"Python: ✓ IMPACTO CONFIRMADO!")
    print(f"Python: Latitude: {short_range_result['impact_data']['impact_location']['latitude']:.2f}°")
    print(f"Python: Longitude: {short_range_result['impact_data']['impact_location']['longitude']:.2f}°")
    
    # Prepara trajetórias para o JS
    final_trajectories_data = {}
    for body in all_bodies:
        traj_points = [{
            "t": point["time_days"] * DAY_TO_S,
            "x": point["pos_au"][0] * AU_TO_M,
            "y": point["pos_au"][1] * AU_TO_M,
            "z": 0.0
        } for point in trajectories[body.name]]
        
        final_trajectories_data[body.name] = traj_points
    
    # --- Anexar metadados úteis para o front-end (timestamps / origem dos dados)
    try:
        short_range_result['simulation_start_time_utc'] = datetime.datetime.utcnow().isoformat() + 'Z'
    except Exception:
        pass

    try:
        if 'approach_data' in locals() and approach_data is not None:
            short_range_result['neo_close_approach_date_full'] = approach_data.get('close_approach_date_full')
    except Exception:
        pass

    # --- Construir resultado composto contendo as trajetórias de longa distância e o resultado curto ---
    composite = {}
    composite['short_range'] = short_range_result
    composite['long_range_trajectories'] = final_trajectories_data

    # Preferir mostrar a trajetória longa do NEO como a 'trajectory_points' principal para a UI
    try:
        neo_name = neo.name if hasattr(neo, 'name') else selected_neo.get('name')
        if neo_name in final_trajectories_data and len(final_trajectories_data[neo_name]) > 0:
            composite['trajectory_points'] = final_trajectories_data[neo_name]
            # calcular duração a partir do último ponto
            last_t = composite['trajectory_points'][-1]['t']
            composite['total_duration_sec'] = last_t
            # tentar inferir um dt razoável a partir dos primeiros dois pontos
            try:
                if len(composite['trajectory_points']) > 1:
                    composite['dt'] = composite['trajectory_points'][1]['t'] - composite['trajectory_points'][0]['t']
                else:
                    composite['dt'] = short_range_result.get('dt', 0.1)
            except Exception:
                composite['dt'] = short_range_result.get('dt', 0.1)
        else:
            # fallback para o resultado de curta distância (quando não há trajetória longa válida)
            composite['trajectory_points'] = short_range_result.get('trajectory_points', [])
            composite['total_duration_sec'] = short_range_result.get('total_duration_sec', 0)
            composite['dt'] = short_range_result.get('dt', 0.1)
    except Exception:
        composite['trajectory_points'] = short_range_result.get('trajectory_points', [])
        composite['total_duration_sec'] = short_range_result.get('total_duration_sec', 0)
        composite['dt'] = short_range_result.get('dt', 0.1)

    # Propagar o impact_data e alguns campos resumidos para compatibilidade
    composite['impact_data'] = short_range_result.get('impact_data', {})
    composite['simulation_parameters'] = short_range_result.get('simulation_parameters', {})

    return composite

# Alias para compatibilidade
run_full_simulation = run_backend_simulation
