import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

// ===================================================================================
// CONFIGURAÇÃO E CONSTANTES
// ===================================================================================
const API_KEY = 'gDl4xdcQzy9QyF1MFNLXBSlqfw0MbafYogU5coVZ';
const AU_TO_KM = 1.496e+8; // Para escalonamento visual
const SCALE_FACTOR = 1 / (AU_TO_KM * 10); // Escala para tornar o sistema solar visível

// ===================================================================================
// REFERÊNCIAS DO DOM
// ===================================================================================
const loadingOverlay = document.getElementById('loading-overlay');
const loadingText = document.getElementById('loading-text');
const progressBarContainer = document.querySelector('.progress-bar-container');
const progressBar = document.getElementById('progress-bar');
const asteroidMenu = document.getElementById('asteroid-menu');
const asteroidList = document.getElementById('asteroid-list');
const canvas = document.getElementById('webgl-canvas');
const telemetryPanel = document.getElementById('telemetry-panel');
const timelineContainer = document.getElementById('timeline-container');
const playPauseBtn = document.getElementById('play-pause-btn');
const timelineSlider = document.getElementById('timeline-slider');
const speedSelect = document.getElementById('speed-select');

// ===================================================================================
// ESTADO GLOBAL DA APLICAÇÃO
// ===================================================================================
let pyodide = null;
let runPythonSimulation = null;
let scene, camera, renderer, controls;
let celestialObjects = {}; // Guarda referências para os meshes (Sun, Earth, etc.)
let simulationData = null;
let animationState = {
    isPlaying: false,
    currentTime: 0,
    totalDuration: 0,
    speed: 100000,
};

// ===================================================================================
// INICIALIZAÇÃO
// ===================================================================================

/**
 * Função principal que inicializa todo o sistema.
 */
async function main() {
    await initPyodide();
    await fetchAndDisplayAsteroids();
    loadingOverlay.style.display = 'none';
    asteroidMenu.style.display = 'block';
}

/**
 * Carrega e inicializa o ambiente Pyodide e o script Python.
 */
async function initPyodide() {
    loadingText.textContent = 'Carregando Python no navegador...';
    pyodide = await loadPyodide();
    
    loadingText.textContent = 'Instalando dependências (numpy)...';
    await pyodide.loadPackage('numpy');
    
    // Coloque seu código Python aqui (para simplificar, não faremos um fetch)
    loadingText.textContent = 'Carregando script de simulação...';
    try {
        const response = await fetch('long_range_sim.py');
        const pythonCode = await response.text();
        await pyodide.runPythonAsync(pythonCode);
    } catch (error) {
        console.error("Falha ao carregar o script Python:", error);
        loadingText.textContent = "Erro: Não foi possível carregar 'simulation.py'. Verifique o console.";
        throw error; // Interrompe a execução
    }
    
    runPythonSimulation = pyodide.globals.get('run_full_simulation');
}

// ===================================================================================
// LÓGICA DA API E UI
// ===================================================================================

/**
 * Busca asteroides da API da NASA e popula o menu.
 */
async function fetchAndDisplayAsteroids() {
    loadingText.textContent = 'Buscando asteroides próximos...';
    const today = new Date().toISOString().split('T')[0];
    const sevenDaysLater = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString().split('T')[0];
    const apiUrl = `https://api.nasa.gov/neo/rest/v1/feed?start_date=${today}&end_date=${sevenDaysLater}&api_key=${API_KEY}`;

    try {
        const response = await fetch(apiUrl);
        if (!response.ok) throw new Error(`Erro na API da NASA: ${response.statusText}`);
        const data = await response.json();
        
        const asteroids = Object.values(data.near_earth_objects).flat();
        populateAsteroidMenu(asteroids);
    } catch (error) {
        console.error("Falha ao buscar dados dos asteroides:", error);
        loadingText.textContent = `Erro: ${error.message}. Por favor, recarregue a página.`;
    }
}

/**
 * Preenche a lista de UI com os asteroides.
 * @param {Array} asteroids - Array de objetos de asteroides da API.
 */
function populateAsteroidMenu(asteroids) {
    asteroidList.innerHTML = '';
    asteroids.forEach(asteroid => {
        const li = document.createElement('li');
        li.textContent = `${asteroid.name} (Diâmetro: ~${Math.round(asteroid.estimated_diameter.meters.estimated_diameter_max)}m)`;
        li.addEventListener('click', () => onAsteroidSelected(asteroid));
        asteroidList.appendChild(li);
    });
}

/**
 * Callback para quando um asteroide é selecionado. Inicia a simulação.
 * @param {Object} asteroidData - O objeto JSON completo do asteroide.
 */
async function onAsteroidSelected(asteroidData) {
    asteroidMenu.style.display = 'none';
    loadingOverlay.style.display = 'flex';
    loadingText.textContent = `Calculando trajetória para ${asteroidData.name}...`;
    progressBarContainer.style.display = 'block';
    progressBar.style.width = '0%';

    try {
        const jsCallback = (progress) => {
            progressBar.style.width = `${progress}%`;
        };
        
        // Converte o objeto JS para um Proxy Pyodide antes de passar para o Python
        const asteroidProxy = pyodide.toPy(asteroidData);
        const resultProxy = await runPythonSimulation(asteroidProxy, jsCallback);
        
        if (!resultProxy) {
             throw new Error("A simulação não resultou em um impacto. Tente outro asteroide.");
        }
      
        simulationData = resultProxy.toJs({ dict_converter: Object.fromEntries });
        resultProxy.destroy(); // Limpa a memória

        loadingOverlay.style.display = 'none';
        
        // Inicializa a cena 3D e a UI de simulação
        initThreeScene(simulationData);
        setupTimelineControls(simulationData);
        displayTelemetry(simulationData.impact_data);
        
        telemetryPanel.style.display = 'grid';
        timelineContainer.style.display = 'flex';
        
    } catch (error) {
        console.error("Erro durante a simulação Python:", error);
        loadingText.textContent = `Erro na simulação: ${error.message}`;
        progressBarContainer.style.display = 'none';
    }
}

/**
 * Atualiza o painel de telemetria com os dados do impacto.
 * @param {Object} impactData - Dados do impacto.
 */
function displayTelemetry(impactData) {
    const lat = impactData.impact_location.latitude.toFixed(2);
    const lon = impactData.impact_location.longitude.toFixed(2);
    const vel = (impactData.impact_velocity_mps / 1000).toFixed(2);
    const energy = impactData.kinetic_energy_joules.toExponential(2);

    document.getElementById('impact-location').innerHTML = `<strong>Local:</strong> Lat ${lat}°, Lon ${lon}°`;
    document.getElementById('impact-velocity').innerHTML = `<strong>Velocidade:</strong> ${vel} km/s`;
    document.getElementById('impact-energy').innerHTML = `<strong>Energia:</strong> ${energy} Joules`;
}


// ===================================================================================
// LÓGICA DO THREE.JS E ANIMAÇÃO
// ===================================================================================

/**
 * Configura e inicializa a cena 3D.
 * @param {Object} data - Dados completos da simulação.
 */
function initThreeScene(data) {
    // --- Configuração básica ---
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(75, window.innerWidth / window.innerHeight, 0.1, 5000);
    camera.position.set(0, 150, 100); // Visão de cima, levemente angulada

    renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(window.devicePixelRatio);
    
    controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    // --- Iluminação ---
    scene.add(new THREE.AmbientLight(0x404040, 2));
    const sunLight = new THREE.PointLight(0xffffff, 3, 0, 0);
    scene.add(sunLight);

    // --- Skybox ---
    const loader = new THREE.CubeTextureLoader();
    const texture = loader.load([
        './assets/2k_stars.jpg',
        './assets/2k_stars.jpg',
        './assets/2k_stars.jpg',
    ]);
    scene.background = texture;
    
    // --- Criação de Corpos e Trajetórias ---
    const trajectories = data.long_range_trajectories;
    for (const bodyName in trajectories) {
        // Criar o objeto 3D
        createCelestialBody(bodyName);
        
        // Desenhar a linha de trajetória
        const points = trajectories[bodyName].map(p => new THREE.Vector3(p.x, p.z, p.y).multiplyScalar(SCALE_FACTOR));
        const geometry = new THREE.BufferGeometry().setFromPoints(points);
        const material = new THREE.LineBasicMaterial({ color: getBodyColor(bodyName) });
        const line = new THREE.Line(geometry, material);
        scene.add(line);
    }
    
    // Posiciona a câmera para focar no Sol
    controls.target.set(0, 0, 0);
    
    // Inicia o loop de animação
    animate();
}

/**
 * Cria e adiciona um corpo celeste (esfera) à cena.
 * @param {string} name - Nome do corpo.
 */
function createCelestialBody(name) {
    let geometry, material;
    const isAsteroid = !['Sun', 'Mercury', 'Venus', 'Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune'].includes(name);

    if (name === 'Sun') {
        geometry = new THREE.SphereGeometry(15, 32, 32);
        material = new THREE.MeshBasicMaterial({ color: 0xffff00 });
    } else {
        geometry = new THREE.SphereGeometry(isAsteroid ? 2 : 5, 32, 32);
        material = new THREE.MeshStandardMaterial({ color: getBodyColor(name), roughness: 0.8 });
    }
    
    const mesh = new THREE.Mesh(geometry, material);
    celestialObjects[name] = mesh;
    scene.add(mesh);
}

/**
 * Retorna uma cor baseada no nome do corpo celeste.
 */
function getBodyColor(name) {
    const colors = {
        'Sun': 0xffff00, 'Mercury': 0xaaaaaa, 'Venus': 0xffa500, 'Earth': 0x00aaff,
        'Mars': 0xff4500, 'Jupiter': 0xffd700, 'Saturn': 0xf0e68c, 'Uranus': 0xadd8e6, 'Neptune': 0x0000ff
    };
    return colors[name] || 0xff00ff; // Roxo para asteroides
}


/**
 * O loop principal de renderização.
 */
let lastTimestamp = 0;
function animate(timestamp) {
    requestAnimationFrame(animate);
    const deltaTime = (timestamp - lastTimestamp) / 1000 || 0;
    lastTimestamp = timestamp;

    if (animationState.isPlaying) {
        animationState.currentTime += deltaTime * animationState.speed;
        if (animationState.currentTime > animationState.totalDuration) {
            animationState.currentTime = 0; // Loop
        }
        timelineSlider.value = animationState.currentTime / animationState.totalDuration;
    }

    updateObjectPositions();
    
    controls.update();
    renderer.render(scene, camera);
}


/**
 * Atualiza a posição dos objetos na cena com base no tempo atual da animação.
 */
function updateObjectPositions() {
    if (!simulationData) return;
    
    const trajectories = simulationData.long_range_trajectories;
    for (const name in celestialObjects) {
        if (trajectories[name]) {
            const pos = getInterpolatedPosition(trajectories[name], animationState.currentTime);
            celestialObjects[name].position.set(pos.x, pos.z, pos.y).multiplyScalar(SCALE_FACTOR);
        }
    }
}


/**
 * Encontra a posição de um corpo em um tempo específico interpolando a trajetória.
 */
function getInterpolatedPosition(trajectory, time) {
    if (trajectory.length === 0) return new THREE.Vector3();

    // Encontra os dois pontos da trajetória entre os quais o tempo atual se encontra
    const index = trajectory.findIndex(p => p.t > time);
    
    if (index === -1) return trajectory[trajectory.length - 1]; // Fim da simulação
    if (index === 0) return trajectory[0]; // Início da simulação

    const p1 = trajectory[index - 1];
    const p2 = trajectory[index];
    
    // Fator de interpolação (alpha)
    const alpha = (time - p1.t) / (p2.t - p1.t);
    
    // Interpolação linear
    const x = p1.x + alpha * (p2.x - p1.x);
    const y = p1.y + alpha * (p2.y - p1.y);
    const z = p1.z + alpha * (p2.z - p1.z);
    
    return {x, y, z};
}

// ===================================================================================
// CONTROLES DE UI E EVENTOS
// ===================================================================================

/**
 * Configura os event listeners para os controles da timeline.
 */
function setupTimelineControls(data) {
    animationState.totalDuration = data.total_duration_sec;
    animationState.currentTime = 0;

    playPauseBtn.onclick = () => {
        animationState.isPlaying = !animationState.isPlaying;
        playPauseBtn.textContent = animationState.isPlaying ? 'Pause' : 'Play';
    };

    timelineSlider.oninput = () => {
        animationState.currentTime = timelineSlider.value * animationState.totalDuration;
        if (!animationState.isPlaying) {
            updateObjectPositions();
        }
    };
    
    speedSelect.onchange = (e) => {
        animationState.speed = Number(e.target.value);
    };
}


/**
 * Redimensiona o canvas e a câmera quando a janela muda de tamanho.
 */
window.addEventListener('resize', () => {
    if (camera) {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
    }
    if (renderer) {
        renderer.setSize(window.innerWidth, window.innerHeight);
    }
});

// ===================================================================================
// INICIAR APLICAÇÃO
// ===================================================================================
document.addEventListener('DOMContentLoaded', main);