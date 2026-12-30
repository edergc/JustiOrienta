const API = "/api/v1";

// Modo offline esencial: deja disponible la app y lo ultimo ya visto
// (sedes, dependencias de una sede) sin conexion. No requiere backend
// nuevo ni cambia el buscador en linea -- ver app/static/sw.js.
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // Sin service worker el sitio sigue funcionando igual con conexion,
      // solo pierde el respaldo offline -- no es un error que deba
      // interrumpir nada.
    });
  });
}

const EJEMPLOS = [
  "1 juzgado constitucional",
  "recursos humanos",
  "informatica",
  "mesa de partes",
];

const chipsBox = document.getElementById("chips");
EJEMPLOS.forEach((ej) => {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = ej;
  b.addEventListener("click", () => {
    document.getElementById("buscar").value = ej;
    actualizarBotonLimpiar();
    buscarYRenderizar(ej);
    document.getElementById("buscar").focus();
  });
  chipsBox.appendChild(b);
});

// ── "¿Qué necesitas hacer?" -- chips de tarea, no de ejemplo de texto ──
// Mismo espíritu que el "why do you need a court?" de GOV.UK: antes de
// escribir nada, ofrecer las tareas más frecuentes de un ciudadano que
// llega a la Corte. Cada una resuelve distinto:
// - "buscar": es, en el fondo, una búsqueda de texto normal -- se elige el
//   término real que sí encuentra la dependencia correcta en el catálogo
//   (verificado contra la búsqueda pública, no adivinado).
// - "ayuda": Justicia Orienta es un directorio, no un sistema de consulta
//   de expedientes -- inventar una búsqueda para eso devolvería resultados
//   falsos con confianza (ver nlp.py: "nunca inventar, siempre poder
//   explicar por qué se sugirió algo"). Se manda a orientación humana con
//   una nota honesta, en vez de fingir que el sistema sabe responder esto.
const TAREAS = [
  { etiqueta: "Presentar una demanda o escrito", tipo: "buscar", valor: "mesa de partes" },
  { etiqueta: "Pagar una multa", tipo: "buscar", valor: "multa" },
  {
    etiqueta: "Consultar mi caso o expediente",
    tipo: "ayuda",
    valor: "Justicia Orienta todavía no consulta el estado de expedientes judiciales -- solo ubica dependencias, servicios y trámites. Para el estado de tu caso, pregunta en Mesa de Partes o en el módulo de orientación.",
  },
];

const chipsTareasBox = document.getElementById("chips-tareas");
TAREAS.forEach((tarea) => {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = tarea.etiqueta;
  b.addEventListener("click", () => {
    if (tarea.tipo === "ayuda") {
      mostrarNecesitoAyuda(tarea.valor);
      return;
    }
    document.getElementById("buscar").value = tarea.valor;
    actualizarBotonLimpiar();
    buscarYRenderizar(tarea.valor);
    document.getElementById("buscar").focus();
  });
  chipsTareasBox.appendChild(b);
});

document.querySelectorAll(".tile-btn[data-ej]").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById("buscar").value = b.dataset.ej;
    actualizarBotonLimpiar();
    buscarYRenderizar(b.dataset.ej);
    document.getElementById("buscar").focus();
  });
});

function badgeLabel(tipo) {
  return { jurisdiccional: "Jurisdiccional", administrativa: "Administrativa", servicio: "Servicio" }[tipo] || tipo;
}

function leerTexto(texto) {
  if (!("speechSynthesis" in window)) {
    alert("La lectura en voz alta no está disponible en este navegador.");
    return;
  }
  const u = new SpeechSynthesisUtterance(texto);
  u.lang = "es-PE";
  // "Habla más despacio" (ProyectoJusticia22.doc, sección "Justi"): la Web
  // Speech API ya soporta rate de forma nativa y gratuita -- solo faltaba
  // exponerlo como preferencia, igual que alto contraste o texto grande.
  u.rate = localStorage.getItem("jo_vozLenta") === "1" ? 0.75 : 1;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

function leerEnVozAlta(dep) {
  const enOtraSede = sedeContextoId && dep.sede && dep.sede.id !== sedeContextoId;
  const partes = [
    `${dep.nombre}.`,
    dep.titular ? `A cargo de ${dep.titular}.` : "",
    dep.sede ? `Se encuentra en ${dep.sede.nombre}` : "",
    dep.piso ? `, piso ${dep.piso}` : "",
    dep.oficina && dep.oficina !== "—" ? `, oficina ${dep.oficina}.` : ".",
    dep.telefono ? `Teléfono o anexo: ${dep.telefono}.` : "",
    enOtraSede ? `Ojo: esto está en otra sede distinta a donde te encuentras ahora.` : "",
    enOtraSede && dep.sede.direccion ? `Dirección: ${dep.sede.direccion}.` : "",
    dep.horario ? `Horario: ${dep.horario}.` : "",
    dep.ruta_accesible ? "Cuenta con ruta accesible." : "",
    dep.instrucciones_internas ? `Cómo llegar dentro del edificio: ${dep.instrucciones_internas}` : "",
  ];
  leerTexto(partes.join(" "));
}

function tarjeta(dep) {
  const el = document.createElement("article");
  el.className = "card";
  const nombreSede = dep.sede ? dep.sede.nombre : null;
  const direccion = (dep.sede && dep.sede.direccion) || [nombreSede, "Cercado de Lima"].filter(Boolean).join(", ");
  const osmQuery = encodeURIComponent(direccion || nombreSede || dep.nombre);
  const enOtraSede = Boolean(sedeContextoId && dep.sede && dep.sede.id !== sedeContextoId);

  const servicios = (dep.servicios_detalle || [])
    .map((s) => `<li><strong>${escaparHtmlPublico(s.nombre)}</strong>${s.requisitos ? " — " + escaparHtmlPublico(s.requisitos) : ""}</li>`)
    .join("");
  const nombreSedeSeguro = escaparHtmlPublico(nombreSede);
  const direccionSegura = escaparHtmlPublico(direccion);

  el.innerHTML = `
    <div class="card-top">
      <h2>${escaparHtmlPublico(dep.nombre)}</h2>
      <span class="badge ${dep.tipo}">${badgeLabel(dep.tipo)}</span>
    </div>
    <p class="meta"><strong>${nombreSede ? nombreSedeSeguro : "Sede no registrada"}</strong>${dep.piso ? " — Piso " + escaparHtmlPublico(dep.piso) : ""}${dep.oficina ? ", oficina " + escaparHtmlPublico(dep.oficina) : ""}</p>
    ${dep.titular ? `<p class="meta"><strong>A cargo:</strong> ${escaparHtmlPublico(dep.titular)}</p>` : ""}
    ${dep.telefono ? `<p class="meta"><strong>Teléfono / anexo:</strong> ${escaparHtmlPublico(dep.telefono)}</p>` : ""}
    ${enOtraSede ? `
      <div class="otra-sede">
        Esto está en otra sede, no en la que estás ahora.
        <span>${nombreSedeSeguro}${direccion ? " — " + direccionSegura : ""}</span>
      </div>` : ""}
    ${dep.horario ? `<p class="meta">Horario: ${escaparHtmlPublico(dep.horario)}</p>` : ""}
    ${dep.servicios ? `<p class="meta">${escaparHtmlPublico(dep.servicios)}</p>` : ""}
    ${servicios ? `<ul class="meta" style="padding-left:1.1rem; margin-top:0.4rem;">${servicios}</ul>` : ""}
    ${dep.instrucciones_internas ? `<p class="meta"><strong>Cómo llegar dentro del edificio:</strong> ${escaparHtmlPublico(dep.instrucciones_internas)}</p>` : ""}
    <div class="a11y-row">
      ${dep.rampa || (dep.sede && dep.sede.rampa) ? "<span>Rampa</span>" : ""}
      ${dep.ascensor || (dep.sede && dep.sede.ascensor) ? "<span>Ascensor</span>" : ""}
      ${dep.banio_accesible || (dep.sede && dep.sede.banio_accesible) ? "<span>Baño accesible</span>" : ""}
    </div>
    <div class="card-actions">
      <button class="primary" type="button" data-leer>🔊 Escuchar</button>
      <button type="button" data-lsp aria-expanded="false">🤟 Ver en lengua de señas</button>
      ${!enOtraSede && dep.sede ? `<button type="button" data-ruta-interna>🧭 ¿Cómo llego desde aquí?</button>` : ""}
      <a href="https://www.openstreetmap.org/search?query=${osmQuery}" target="_blank" rel="noopener">${enOtraSede ? "Cómo llegar hasta esa sede" : "Cómo llegar"} (OpenStreetMap)</a>
      ${dep.sede ? `<button type="button" data-ver-sede>🏛️ Ver ficha completa de ${enOtraSede ? "esa" : "esta"} sede</button>` : ""}
    </div>
    <div class="lsp-panel" style="display:none;"></div>
    <div class="ruta-interna-panel" style="display:none;"></div>
  `;
  el.querySelector("[data-leer]").addEventListener("click", () => leerEnVozAlta(dep));
  el.querySelector("[data-lsp]").addEventListener("click", () => alternarLSP(el, dep));
  const btnRuta = el.querySelector("[data-ruta-interna]");
  if (btnRuta) btnRuta.addEventListener("click", () => alternarRutaInterna(el, dep));
  const btnVerSede = el.querySelector("[data-ver-sede]");
  if (btnVerSede) btnVerSede.addEventListener("click", () => mostrarDependenciasDeSede(dep.sede.id));
  return el;
}

// ── Intérprete virtual de lengua de señas (LSP) ──
// Encadena clips de señas grabados por una persona que sabe LSP (ver
// app/lsp.py): nunca genera señas. Si a la respuesta le falta alguna seña, el
// servidor responde disponible=false y aquí se muestra solo el texto simple y
// la salida a un intérprete humano -- nunca una respuesta en señas a medias.
function lspActivo() {
  return document.documentElement.getAttribute("data-lsp") === "on";
}

function aplicarLSP(activo) {
  document.documentElement.setAttribute("data-lsp", activo ? "on" : "off");
  try { localStorage.setItem("jo_lsp", activo ? "1" : "0"); } catch {}
  document.getElementById("btn-lsp").setAttribute("aria-pressed", String(activo));
}

function esperar(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

// Una seña = un clip corto. Se resuelve al terminar, al fallar, o a los 10 s
// como tope (un clip dañado no debe congelar toda la secuencia).
function reproducirClip(video, url, velocidad) {
  return new Promise((resolve) => {
    let tope = null;
    const fin = () => {
      video.onended = null;
      video.onerror = null;
      clearTimeout(tope);
      resolve();
    };
    video.onended = fin;
    video.onerror = fin;
    tope = setTimeout(fin, 10000);
    video.defaultPlaybackRate = velocidad;
    video.src = url;
    video.playbackRate = velocidad;
    video.play().catch(fin);
  });
}

async function reproducirSenas(player, senas) {
  const turno = (player._turno = (player._turno || 0) + 1);
  const video = player.querySelector("video");
  const cartel = player.querySelector(".lsp-cartel");
  const leyenda = player.querySelector(".lsp-leyenda");
  const velocidad = player.dataset.lento === "1" ? 0.6 : 1;
  for (let i = 0; i < senas.length; i++) {
    // Otro "Repetir" o la tarjeta ya cerrada: esta secuencia se abandona.
    if (player._turno !== turno || !player.isConnected) return;
    const s = senas[i];
    const nombre = s.significado || s.glosa.replaceAll("-", " ").toLowerCase();
    leyenda.textContent = `Seña ${i + 1} de ${senas.length}: ${nombre}`;
    if (s.video_url) {
      cartel.hidden = true;
      video.hidden = false;
      await reproducirClip(video, s.video_url, velocidad);
    } else {
      // Seña de demostración sin video: se muestra su nombre, nunca un
      // movimiento inventado.
      video.hidden = true;
      cartel.hidden = false;
      cartel.textContent = s.glosa.replaceAll("-", " ");
      await esperar(1500 / velocidad);
    }
  }
  if (player._turno === turno) leyenda.textContent = "Fin. Toca \"Repetir\" para verlo otra vez.";
}

function pedirQueMeEscriban(dep) {
  mostrarNecesitoAyuda("Si eres una persona sorda, podemos atenderte por escrito o coordinar un intérprete de lengua de señas.");
  abrirFormularioSolicitud();
  const motivo = document.getElementById("sol-motivo");
  if (motivo) {
    motivo.value = `Soy una persona sorda. Necesito orientación por escrito o con intérprete de lengua de señas sobre: ${dep.nombre}.`;
  }
}

async function alternarLSP(tarjetaEl, dep) {
  const panel = tarjetaEl.querySelector(".lsp-panel");
  const boton = tarjetaEl.querySelector("[data-lsp]");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    panel.innerHTML = ""; // corta cualquier secuencia en curso (isConnected)
    boton.setAttribute("aria-expanded", "false");
    return;
  }
  panel.style.display = "block";
  boton.setAttribute("aria-expanded", "true");
  panel.innerHTML = `<p class="hint">Cargando…</p>`;
  const params = sedeContextoId ? `?sede_contexto=${sedeContextoId}` : "";
  let data;
  try {
    const res = await fetch(`${API}/lsp/dependencias/${dep.id}${params}`);
    if (!res.ok) throw new Error();
    data = await res.json();
  } catch {
    panel.innerHTML = `<p class="hint">No pudimos cargar la respuesta en señas. Intenta de nuevo.</p>`;
    return;
  }

  const ayudaHumana = `
    <p class="lsp-ayuda">¿Prefieres una persona? Pide un intérprete de lengua de señas en el módulo de orientación de la sede, o pide que te escribamos.
      <button type="button" class="btn secondary" data-lsp-escribir>✍️ Que me escriban</button>
    </p>`;

  if (!data.disponible) {
    panel.innerHTML = `
      <div class="lsp-player">
        <p class="lsp-aviso">Todavía no tenemos esta respuesta en lengua de señas.</p>
        <p class="lsp-texto">${escaparHtmlPublico(data.texto)}</p>
        ${ayudaHumana}
      </div>`;
  } else {
    panel.innerHTML = `
      <div class="lsp-player" role="region" aria-label="Respuesta en lengua de señas">
        ${data.demostracion ? `<p class="lsp-demo">Demostración: estas señas todavía no fueron grabadas por un intérprete. No las uses como respuesta real.</p>` : ""}
        <div class="lsp-escenario">
          <video muted playsinline preload="auto" aria-hidden="true"></video>
          <div class="lsp-cartel" hidden></div>
        </div>
        <p class="lsp-leyenda" aria-live="polite"></p>
        <div class="lsp-controles">
          <button type="button" class="btn secondary" data-lsp-repetir>↻ Repetir</button>
          <button type="button" class="btn secondary" data-lsp-lento aria-pressed="false">🐢 Más lento</button>
        </div>
        <p class="lsp-texto">${escaparHtmlPublico(data.texto)}</p>
        ${ayudaHumana}
      </div>`;
    const player = panel.querySelector(".lsp-player");
    panel.querySelector("[data-lsp-repetir]").addEventListener("click", () => reproducirSenas(player, data.senas));
    const btnLento = panel.querySelector("[data-lsp-lento]");
    btnLento.addEventListener("click", () => {
      const lento = player.dataset.lento !== "1";
      player.dataset.lento = lento ? "1" : "0";
      btnLento.setAttribute("aria-pressed", String(lento));
      reproducirSenas(player, data.senas);
    });
    reproducirSenas(player, data.senas);
  }
  panel.querySelector("[data-lsp-escribir]").addEventListener("click", () => pedirQueMeEscriban(dep));
}

// Wayfinding auto-declarado dentro de un edificio (Fase 4, "mapa interno"):
// el ciudadano elige en cuál de los puntos reconocibles de la sede está
// parado, y el sistema arma la ruta paso a paso hasta la dependencia. Se
// consulta bajo demanda (recién al hacer clic), no en cada tarjeta, para no
// pedir datos que la mayoría de resultados todavía no tiene cargados.
async function alternarRutaInterna(tarjetaEl, dep) {
  const panel = tarjetaEl.querySelector(".ruta-interna-panel");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    return;
  }
  panel.style.display = "block";
  panel.innerHTML = `<p class="hint">Cargando…</p>`;
  try {
    const puntos = await (await fetch(`${API}/sedes/${dep.sede.id}/puntos-partida`)).json();
    if (!puntos.length) {
      panel.innerHTML = `<p class="hint">Todavía no hay una ruta interna cargada para esta sede.</p>`;
      return;
    }
    panel.innerHTML = `
      <label style="font-weight:700; font-size:0.9rem;">¿Dónde estás ahora?</label>
      <div class="search-row" style="margin-top:0.4rem;">
        <select>${puntos.map((p) => `<option value="${p.id}">${escaparHtmlPublico(p.nombre)}${p.piso ? " (piso " + escaparHtmlPublico(p.piso) + ")" : ""}</option>`).join("")}</select>
        <button type="button" class="go">Ver ruta</button>
      </div>
      <label style="display:flex; align-items:center; gap:0.4rem; margin-top:0.5rem; font-size:0.88rem;">
        <input type="checkbox" data-accesible /> Necesito una ruta accesible (sin escaleras)
      </label>
      <div class="ruta-resultado"></div>
    `;
    panel.querySelector("button.go").addEventListener("click", () => calcularYMostrarRuta(panel, dep));
  } catch {
    panel.innerHTML = `<p class="hint">No pudimos cargar los puntos de referencia. Intenta de nuevo.</p>`;
  }
}

// ── Mapa visual del Nivel 1 (Sede Javier Alzamora Valdez) ──
// Diagrama esquemático propio (formas dibujadas a mano, no una copia de
// ningún plano de terceros) que respeta la disposición real documentada:
// planta en forma de abanico curvo, auditorio al fondo, dos bloques (A hacia
// Av. Abancay, B hacia Av. Nicolás de Piérola) y la plaza semicircular al
// frente. Las posiciones de cada punto (pos_x/pos_y, 0-100) se cargaron a
// mano comparando el plano real -- ver app/cargar_mapa_jav_nivel1.py.
const MAPA_FONDO_SVG = `
  <path class="mapa-edificio" d="M12,55 C8,35 20,15 42,10 C55,6 70,8 80,14
    C92,18 95,30 90,42 C88,55 85,62 78,68 C74,76 68,84 58,90
    C50,95 50,95 42,90 C32,84 26,76 22,68 C15,62 12,58 12,55 Z" />
  <path class="mapa-plaza" d="M30,90 C36,98 64,98 70,90 L70,100 L30,100 Z" />
  <text class="mapa-rotulo" x="6" y="45" transform="rotate(-70 6 45)">Av. Nicolás de Piérola</text>
  <text class="mapa-rotulo" x="94" y="45" transform="rotate(70 94 45)">Av. Abancay</text>
  <text class="mapa-rotulo" x="72" y="9" transform="rotate(28 72 9)">Jr. Apurímac</text>
  <text class="mapa-rotulo" x="50" y="99" text-anchor="middle">Plaza</text>
`;

function renderMapaSVG(pasos) {
  const ultimo = pasos.length - 1;
  const linea = pasos.map((p) => `${p.pos_x},${p.pos_y}`).join(" ");
  const pines = pasos
    .map((p, i) => {
      const esOrigen = i === 0;
      const esDestino = i === ultimo;
      const clase = esOrigen ? "origen" : esDestino ? "destino" : "punto";
      const r = esOrigen || esDestino ? 2.6 : 1.5;
      const etiqueta =
        esOrigen ? "Estás aquí" : esDestino ? escaparHtmlPublico(p.nombre) : null;
      const texto = etiqueta
        ? `<text class="mapa-pin-etiqueta ${esDestino ? "destino" : ""}" x="${p.pos_x}" y="${p.pos_y - r - 1.6}" text-anchor="middle">${etiqueta}</text>`
        : "";
      return `<g><title>${escaparHtmlPublico(p.nombre)}</title><circle class="mapa-pin ${clase}" cx="${p.pos_x}" cy="${p.pos_y}" r="${r}" />${texto}</g>`;
    })
    .join("");
  return `
    <div class="mapa-ruta-contenedor">
      <svg class="mapa-ruta-svg" viewBox="0 0 100 100" role="img" aria-label="Mapa del Nivel 1 con la ruta resaltada" preserveAspectRatio="xMidYMid meet">
        ${MAPA_FONDO_SVG}
        <polyline class="mapa-ruta-linea" points="${linea}" />
        ${pines}
      </svg>
    </div>
  `;
}

// ── Diagrama "planta típica" (pisos 4 al 20) ──
// Esquema propio (formas dibujadas a mano, no una copia del plano de
// terceros) que respeta el patrón real documentado: planta en abanico con
// un hall de ascensores central y dos alas simétricas de oficinas a lo
// largo de un corredor curvo, con una sala de apoyo junto al hall y una
// sala de reuniones al final de cada ala -- el plano documenta dos
// variantes de esa sala de apoyo (pisos 4 al 11: sala de comunicaciones;
// pisos 12 al 20: sala de cómputo + archivo), así que este esquema también
// las distingue. No hay dato de qué oficina exacta ocupa cada punto del
// corredor, así que esas etiquetas son genéricas -- sirve para ubicar el
// tipo de piso al que se llega, no la puerta exacta.
const PISO_TIPICO_MIN = 4;
const PISO_TIPICO_MAX = 20;
const PISO_TIPICO_CORTE_RANGO = 11; // último piso del rango "4 al 11" -- de ahí en adelante, "12 al 20"

const ALA_IZQUIERDA_TIPICA = [[38, 26], [23, 30], [15, 40], [12, 52], [15, 63], [23, 72]];
const ALA_DERECHA_TIPICA = ALA_IZQUIERDA_TIPICA.map(([x, y]) => [100 - x, y]);

function _etiquetasAlaTipica(esRangoBajo) {
  // El primer punto de cada ala (el más cercano al hall) es la sala de
  // apoyo documentada para ese rango de pisos; el último es siempre la
  // sala de reuniones del extremo del ala.
  return esRangoBajo
    ? ["Sala de comunicaciones", "Oficina", "Oficina", "Oficina", "Oficina", "Sala de reuniones"]
    : ["Sala de cómputo", "Archivo", "Oficina", "Oficina", "Oficina", "Sala de reuniones"];
}

function _corredorTipicoPath(puntos) {
  const [inicio, ...resto] = puntos;
  return `M${inicio[0]},${inicio[1]} ` + resto.map(([x, y]) => `L${x},${y}`).join(" ");
}

function renderMapaGenericoSVG(piso, nombreDestino) {
  const pisoNum = parseInt(piso, 10);
  const esRangoBajo = pisoNum <= PISO_TIPICO_CORTE_RANGO;
  const etiquetas = _etiquetasAlaTipica(esRangoBajo);

  const dibujarAla = (puntos) =>
    puntos
      .map(([x, y], i) => {
        const esExtremo = i === 0 || i === puntos.length - 1;
        const clase = esExtremo ? "mapa-sala-tipica" : "mapa-oficina-tipica";
        return `<g><title>${escaparHtmlPublico(etiquetas[i])}</title><rect class="${clase}" x="${x - 3.6}" y="${y - 2.6}" width="7.2" height="5.2" rx="1" /></g>`;
      })
      .join("");

  return `
    <div class="mapa-ruta-contenedor">
      <svg class="mapa-ruta-svg" viewBox="0 0 100 92" role="img" aria-label="Esquema típico del piso ${escaparHtmlPublico(piso)}" preserveAspectRatio="xMidYMid meet">
        <path class="mapa-edificio" d="M50,9 C30,9 16,24 11,44 C7,61 16,77 35,87 C45,91 55,91 65,87
          C84,77 93,61 89,44 C84,24 70,9 50,9 Z" />
        <path class="mapa-corredor" d="${_corredorTipicoPath(ALA_IZQUIERDA_TIPICA)}" />
        <path class="mapa-corredor" d="${_corredorTipicoPath(ALA_DERECHA_TIPICA)}" />
        ${dibujarAla(ALA_IZQUIERDA_TIPICA)}
        ${dibujarAla(ALA_DERECHA_TIPICA)}
        <g><title>Hall de ascensores -- llegaste aquí</title><circle class="mapa-pin origen" cx="50" cy="17" r="3.2" /></g>
        <text class="mapa-pin-etiqueta" x="50" y="10" text-anchor="middle">Hall de ascensores</text>
        <text class="mapa-rotulo-piso" x="50" y="90" text-anchor="middle">Piso ${escaparHtmlPublico(piso)} -- distribución típica (pisos ${esRangoBajo ? "4 al 11" : "12 al 20"})</text>
      </svg>
      <p class="hint mapa-tipica-aviso">Pregunta en este piso por "${escaparHtmlPublico(nombreDestino)}".</p>
    </div>
  `;
}

async function calcularYMostrarRuta(panel, dep) {
  const origenId = panel.querySelector("select").value;
  const accesible = panel.querySelector("[data-accesible]").checked;
  const resultado = panel.querySelector(".ruta-resultado");
  resultado.innerHTML = `<p class="hint">Calculando ruta…</p>`;
  try {
    const res = await fetch(`${API}/ruta?origen_id=${origenId}&dependencia_id=${dep.id}&accesible=${accesible}`);
    if (!res.ok) {
      resultado.innerHTML = accesible
        ? `<p class="hint">Todavía no encontramos una ruta accesible (sin escaleras) hasta ahí. Pregunta en el módulo de orientación.</p>`
        : `<p class="hint">Esta oficina todavía no tiene una ruta interna cargada. Pregunta en el módulo de orientación.</p>`;
      return;
    }
    const ruta = await res.json();
    const pasos = ruta.pasos
      .filter((p) => p.instruccion)
      .map((p) => `<li>${p.instruccion}</li>`)
      .join("");
    const textoCompleto = ruta.pasos
      .filter((p) => p.instruccion)
      .map((p) => p.instruccion)
      .join(". ");
    // El mapa real (con posiciones) solo existe para el Nivel 1. Para los
    // pisos 4-20 (patrón repetido y documentado, aunque sin datos de qué
    // oficina exacta cae dónde) se muestra en cambio un esquema genérico de
    // "planta típica" -- en cualquier otro caso, el aviso de texto de
    // siempre, sin inventar un dibujo que no corresponde.
    const pisoFinal = ruta.pasos[ruta.pasos.length - 1]?.piso;
    const pisoFinalNum = pisoFinal ? parseInt(pisoFinal, 10) : NaN;
    let mapaVisual = "";
    let avisoAproximada = "";
    if (ruta.pasos.every((p) => p.piso === "1" && p.pos_x != null && p.pos_y != null)) {
      mapaVisual = renderMapaSVG(ruta.pasos);
    } else if (ruta.aproximada && pisoFinalNum >= PISO_TIPICO_MIN && pisoFinalNum <= PISO_TIPICO_MAX) {
      mapaVisual = renderMapaGenericoSVG(pisoFinal, ruta.dependencia_nombre);
    } else if (ruta.aproximada) {
      avisoAproximada = `<p class="hint" style="margin-top:0.5rem;">Esta ruta llega hasta el piso correcto -- una vez ahí, pregunta por "${escaparHtmlPublico(ruta.dependencia_nombre)}".</p>`;
    }
    resultado.innerHTML = `
      ${mapaVisual}
      <ol style="padding-left:1.2rem; margin-top:0.6rem;">${pasos || `<li>Ya estás en el punto más cercano a ${escaparHtmlPublico(ruta.dependencia_nombre)}.</li>`}</ol>
      ${avisoAproximada}
      <button type="button" class="primary" data-leer-ruta style="margin-top:0.4rem;">🔊 Escuchar ruta</button>
    `;
    const textoParaLeer = (textoCompleto || `Ya estás cerca de ${ruta.dependencia_nombre}.`) +
      (ruta.aproximada ? ` Una vez ahí, pregunta por ${ruta.dependencia_nombre}.` : "");
    resultado.querySelector("[data-leer-ruta]").addEventListener("click", () => leerTexto(textoParaLeer));
  } catch {
    resultado.innerHTML = `<p class="hint">No pudimos calcular la ruta. Intenta de nuevo.</p>`;
  }
}

function escaparHtmlPublico(valor) {
  return String(valor ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function accesibilidadItemsDeSede(sede) {
  return [
    sede.rampa ? "Rampa de acceso" : null,
    sede.ascensor ? "Ascensor" : null,
    sede.banio_accesible ? "Baño accesible" : null,
    sede.estacionamiento_accesible ? "Estacionamiento accesible" : null,
    sede.personal_asistencia ? "Personal de asistencia disponible" : null,
  ].filter(Boolean);
}

// Mensaje por señal de perfil detectada dentro de una búsqueda normal (ver
// app/nlp.py: detectar_senales_perfil). "accion" es opcional: cuando existe,
// reusa las mismas funciones que ya activan las preferencias del toolbar
// (aplicarFontStep/aplicarContraste) -- nunca inventa una preferencia nueva,
// solo ofrece un atajo a lo que ya existe.
const MENSAJES_SENAL_PERFIL = {
  adulto_mayor: {
    texto: "Puede ser para una persona adulta mayor. Si ayuda, puedes agrandar el texto.",
    etiquetaAccion: "Agrandar texto",
    accion: () => aplicarFontStep(2),
  },
  visual: {
    texto: "Puede ser por dificultad visual. Puedes activar alto contraste y texto grande, o tocar \"🔊 Escuchar\" en cualquier resultado.",
    etiquetaAccion: "Activar alto contraste y texto grande",
    accion: () => { aplicarContraste(true); aplicarFontStep(3); },
  },
  motora: {
    texto: "Puede ser por movilidad reducida. Revisa el ícono de accesibilidad (♿) en cada resultado antes de desplazarte.",
    etiquetaAccion: null,
    accion: null,
  },
  auditiva: {
    texto: "Puede ser por dificultad auditiva. Toda la información también se muestra en texto. Puedes ver cada resultado en lengua de señas.",
    etiquetaAccion: "🤟 Activar lengua de señas",
    accion: () => {
      aplicarLSP(true);
      const primera = document.querySelector("#resultados article.card");
      if (primera && primera.querySelector(".lsp-panel").style.display === "none") primera.querySelector("[data-lsp]").click();
    },
  },
};

function tarjetaSenalPerfil(senales) {
  const el = document.createElement("div");
  el.className = "fallback senal-perfil";
  el.setAttribute("role", "status");
  senales
    .map((s) => MENSAJES_SENAL_PERFIL[s])
    .filter(Boolean)
    .forEach((m) => {
      const p = document.createElement("p");
      p.textContent = m.texto + " ";
      if (m.accion) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary";
        btn.textContent = m.etiquetaAccion;
        btn.addEventListener("click", m.accion);
        p.appendChild(btn);
      }
      el.appendChild(p);
    });
  return el;
}

function tarjetaAccesibilidadSede(sede) {
  const el = document.createElement("article");
  el.className = "card";
  const items = accesibilidadItemsDeSede(sede);
  const texto = items.length
    ? `${sede.nombre} cuenta con: ${items.join(", ")}.`
    : `No tenemos registrada información de accesibilidad confirmada para ${sede.nombre}. Consulta en el módulo de orientación.`;
  el.innerHTML = `
    <div class="card-top">
      <h2>Accesibilidad en ${escaparHtmlPublico(sede.nombre)}</h2>
      <span class="badge servicio">Sede</span>
    </div>
    ${items.length ? `<div class="a11y-row">${items.map((i) => `<span>${i}</span>`).join("")}</div>` : `<p class="meta">${escaparHtmlPublico(texto)}</p>`}
    <div class="card-actions">
      <button class="primary" type="button" data-leer>🔊 Escuchar</button>
    </div>
  `;
  el.querySelector("[data-leer]").addEventListener("click", () => leerTexto(texto));
  return el;
}

// Vuelve a la pantalla de opciones desde cualquier resultado (búsqueda,
// tile, "Estoy aquí" o "Necesito ayuda") -- sin esto, la única forma de
// volver era notar el botón "✕" junto al buscador, que ni siquiera aparece
// cuando se llegó por "Estoy aquí" o "Necesito ayuda" (no tocan ese campo).
function volverAlInicio() {
  const campo = document.getElementById("buscar");
  campo.value = "";
  actualizarBotonLimpiar();
  document.getElementById("panel-estoy-aqui").style.display = "none";
  document.getElementById("resultados").innerHTML = "";
  document.getElementById("feedback-caja").innerHTML = "";
  document.getElementById("estado-vacio").style.display = "block";
}

function botonVolver() {
  const p = document.createElement("p");
  p.style.marginBottom = "0.8rem";
  p.innerHTML = `<button type="button" class="btn secondary" id="btn-volver-opciones">← Volver a las opciones</button>`;
  p.querySelector("button").addEventListener("click", volverAlInicio);
  return p;
}

function tarjetaFichaSede(sede, total) {
  const el = document.createElement("article");
  el.className = "card";
  const itemsA11y = accesibilidadItemsDeSede(sede);
  el.innerHTML = `
    <div class="card-top">
      <h2>${escaparHtmlPublico(sede.nombre)}</h2>
      <span class="badge servicio">Sede</span>
    </div>
    ${sede.direccion ? `<p class="meta"><strong>Dirección:</strong> ${escaparHtmlPublico(sede.direccion)}</p>` : ""}
    ${sede.horario_atencion ? `<p class="meta"><strong>Horario:</strong> ${escaparHtmlPublico(sede.horario_atencion)}</p>` : ""}
    ${sede.telefono ? `<p class="meta"><strong>Teléfono:</strong> ${escaparHtmlPublico(sede.telefono)}</p>` : ""}
    <p class="meta">${total} dependencia${total === 1 ? "" : "s"} publicada${total === 1 ? "" : "s"} en esta sede.</p>
    ${itemsA11y.length
      ? `<div class="a11y-row">${itemsA11y.map((i) => `<span>${i}</span>`).join("")}</div>`
      : `<p class="meta hint">Sin información de accesibilidad confirmada todavía.</p>`}
    <div class="card-actions">
      <a href="${API}/directorio.pdf?sede_id=${sede.id}" target="_blank" rel="noopener">Descargar directorio de esta sede (PDF)</a>
    </div>
  `;
  return el;
}

// ── "Estoy aquí": el ciudadano elige su sede y ve todo lo publicado en ella,
// sin tener que escribir ni hablar una búsqueda ──
async function cargarSedesParaSelector() {
  const sel = document.getElementById("select-sede");
  if (!sel) return;
  try {
    const sedes = await (await fetch(`${API}/sedes`)).json();
    sel.innerHTML = sedes.map((s) => `<option value="${s.id}">${escaparHtmlPublico(s.nombre)}</option>`).join("");
    if (sedeContextoId) sel.value = String(sedeContextoId);
  } catch {
    sel.innerHTML = '<option value="">No se pudo cargar la lista de sedes</option>';
  }
}

// Orden de piso para la ficha de sede: Sótano primero, luego numérico
// ascendente, cualquier otra etiqueta rara al final antes de "sin piso" --
// una sede piloto sola puede tener ~180 dependencias, así que listarlas
// sin agrupar por piso era, en la práctica, una sola lista enorme.
function _clavePiso(piso) {
  if (piso == null || piso === "") return [3, ""];
  const normal = String(piso).trim();
  if (/^s[oó]tano/i.test(normal)) return [0, normal];
  const n = parseInt(normal, 10);
  if (!Number.isNaN(n) && String(n) === normal) return [1, n];
  return [2, normal];
}

function agruparPorPiso(deps) {
  const grupos = new Map();
  for (const dep of deps) {
    const etiqueta = dep.piso ? `Piso ${dep.piso}` : "Sin piso registrado";
    if (!grupos.has(etiqueta)) grupos.set(etiqueta, { piso: dep.piso, items: [] });
    grupos.get(etiqueta).items.push(dep);
  }
  return [...grupos.entries()].sort(([, a], [, b]) => {
    const ka = _clavePiso(a.piso), kb = _clavePiso(b.piso);
    if (ka[0] !== kb[0]) return ka[0] - kb[0];
    if (typeof ka[1] === "number" && typeof kb[1] === "number") return ka[1] - kb[1];
    return String(ka[1]).localeCompare(String(kb[1]), "es");
  });
}

async function mostrarDependenciasDeSede(sedeId) {
  const cont = document.getElementById("resultados");
  const feedback = document.getElementById("feedback-caja");
  document.getElementById("estado-vacio").style.display = "none";
  feedback.innerHTML = "";
  cont.innerHTML = "";
  cont.appendChild(botonVolver());
  const cargando = document.createElement("p");
  cargando.className = "hint";
  cargando.textContent = "Buscando…";
  cont.appendChild(cargando);
  try {
    const [sedes, deps] = await Promise.all([
      fetch(`${API}/sedes`).then((r) => r.json()),
      fetch(`${API}/sedes/${sedeId}/dependencias`).then((r) => r.json()),
    ]);
    const sede = sedes.find((s) => String(s.id) === String(sedeId));
    cargando.remove();
    if (sede) cont.appendChild(tarjetaFichaSede(sede, deps.length));
    if (!deps.length) {
      const aviso = document.createElement("div");
      aviso.className = "fallback";
      aviso.setAttribute("role", "status");
      aviso.textContent = "Todavía no hay dependencias publicadas para esta sede en el sistema. Prueba con el buscador de arriba o acércate al módulo de orientación.";
      cont.appendChild(aviso);
      return;
    }
    agruparPorPiso(deps).forEach(([etiqueta, grupo]) => {
      const h3 = document.createElement("h3");
      h3.className = "grupo-piso";
      h3.textContent = `${etiqueta} — ${grupo.items.length} dependencia${grupo.items.length === 1 ? "" : "s"}`;
      cont.appendChild(h3);
      grupo.items.forEach((dep) => cont.appendChild(tarjeta(dep)));
    });
  } catch {
    cargando.remove();
    const aviso = document.createElement("div");
    aviso.className = "fallback";
    aviso.innerHTML = "<strong>No pudimos conectar con el servidor.</strong> Intenta nuevamente en unos segundos.";
    cont.appendChild(aviso);
  }
}

document.getElementById("tile-estoy-aqui").addEventListener("click", () => {
  const panel = document.getElementById("panel-estoy-aqui");
  panel.style.display = panel.style.display === "none" ? "block" : "none";
});
document.getElementById("btn-ver-sede").addEventListener("click", () => {
  const sel = document.getElementById("select-sede");
  if (sel.value) mostrarDependenciasDeSede(sel.value);
});

// ── "Necesito ayuda": salida siempre disponible a orientación humana, sin
// depender de que el catálogo tenga cargada y publicada la información del
// MAU de cada sede todavía ──
function mostrarNecesitoAyuda(mensajeIntro) {
  const cont = document.getElementById("resultados");
  const feedback = document.getElementById("feedback-caja");
  document.getElementById("estado-vacio").style.display = "none";
  document.getElementById("panel-estoy-aqui").style.display = "none";
  feedback.innerHTML = "";
  cont.innerHTML = "";
  cont.appendChild(botonVolver());
  cont.insertAdjacentHTML("beforeend", `
    <article class="card">
      <div class="card-top">
        <h2>Necesito ayuda</h2>
        <span class="badge servicio">Orientación humana</span>
      </div>
      ${mensajeIntro ? `<p class="meta">${escaparHtmlPublico(mensajeIntro)}</p>` : ""}
      <p class="meta">¿No sabes qué necesitas, o prefieres que una persona te oriente directamente?</p>
      <ul class="meta" style="padding-left:1.1rem;">
        <li>Acércate al <strong>Módulo de Atención al Usuario (MAU)</strong>, ubicado en el ingreso de tu sede.</li>
        <li>O escribe al canal institucional de atención al ciudadano de la Corte.</li>
        <li>También puedes usar el buscador de arriba, o el botón "Estoy aquí" si ya sabes en qué sede estás.</li>
      </ul>
      <div class="card-actions">
        <a href="/api/v1/directorio.pdf" target="_blank" rel="noopener">Descargar directorio completo (PDF)</a>
        <button type="button" class="primary" id="btn-abrir-solicitud">📞 Solicitar que me llamen o me escriban</button>
        <button type="button" id="btn-abrir-consulta-solicitud">🔎 Consultar una solicitud ya hecha</button>
      </div>
      <div id="panel-solicitud" style="display:none; margin-top:0.8rem;"></div>
      <div id="panel-consulta-solicitud" style="display:none; margin-top:0.8rem;"></div>
    </article>
  `);
  document.getElementById("btn-abrir-solicitud").addEventListener("click", abrirFormularioSolicitud);
  document.getElementById("btn-abrir-consulta-solicitud").addEventListener("click", abrirConsultaSolicitud);
}
document.getElementById("tile-necesito-ayuda").addEventListener("click", () => mostrarNecesitoAyuda());

// ── "Solicitar que me llamen o me escriban" (Fase 4) ──
// Un salto real de "buscador" a "atención" sin chat en vivo ni videollamada:
// el ciudadano deja un dato de contacto, alguien del área correspondiente
// lo contacta después. Devuelve un código (JO-2026-NNNNNN) para consultar
// el estado más adelante, sin necesitar cuenta ni contraseña.
function abrirFormularioSolicitud() {
  const panel = document.getElementById("panel-solicitud");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    return;
  }
  document.getElementById("panel-consulta-solicitud").style.display = "none";
  panel.style.display = "block";
  panel.innerHTML = `
    <form id="form-solicitud">
      <div class="field"><label for="sol-nombre">Tu nombre *</label><input id="sol-nombre" required /></div>
      <div class="field"><label for="sol-telefono">Teléfono</label><input id="sol-telefono" type="tel" /></div>
      <div class="field"><label for="sol-correo">Correo</label><input id="sol-correo" type="email" /></div>
      <p class="hint" style="margin:0.2rem 0 0.6rem;">Déjanos un teléfono o un correo para poder contactarte.</p>
      <div class="field"><label for="sol-motivo">¿Qué necesitas? *</label><textarea id="sol-motivo" required></textarea></div>
      <div id="solicitud-error"></div>
      <button class="primary" type="submit">Enviar solicitud</button>
    </form>
  `;
  document.getElementById("form-solicitud").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      nombre_contacto: document.getElementById("sol-nombre").value,
      telefono: document.getElementById("sol-telefono").value || null,
      correo: document.getElementById("sol-correo").value || null,
      motivo: document.getElementById("sol-motivo").value,
    };
    const errorBox = document.getElementById("solicitud-error");
    errorBox.innerHTML = "";
    try {
      const res = await fetch(`${API}/solicitudes-atencion`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        const detalle = Array.isArray(data.detail)
          ? data.detail.map((d) => d.msg).join(" ")
          : data.detail || "No pudimos enviar tu solicitud. Intenta de nuevo.";
        errorBox.innerHTML = `<p class="hint">${escaparHtmlPublico(detalle)}</p>`;
        return;
      }
      panel.innerHTML = `
        <div class="fallback" role="status">
          <p><strong>Solicitud recibida.</strong> Tu código de seguimiento es:</p>
          <p style="font-size:1.3rem; font-weight:700; letter-spacing:0.02em;">${escaparHtmlPublico(data.codigo)}</p>
          <p class="hint">Guárdalo -- lo necesitas para consultar el estado más adelante. Alguien del área correspondiente te contactará.</p>
        </div>
      `;
    } catch {
      errorBox.innerHTML = `<p class="hint">No pudimos conectar con el servidor. Intenta de nuevo en unos segundos.</p>`;
    }
  });
}

function abrirConsultaSolicitud() {
  const panel = document.getElementById("panel-consulta-solicitud");
  if (panel.style.display !== "none") {
    panel.style.display = "none";
    return;
  }
  document.getElementById("panel-solicitud").style.display = "none";
  panel.style.display = "block";
  panel.innerHTML = `
    <div class="search-row">
      <input id="sol-codigo" placeholder="Ej: JO-2026-000145" />
      <button type="button" class="go">Consultar</button>
    </div>
    <div id="consulta-resultado" style="margin-top:0.5rem;"></div>
  `;
  panel.querySelector("button.go").addEventListener("click", async () => {
    const codigo = document.getElementById("sol-codigo").value.trim();
    const resultado = document.getElementById("consulta-resultado");
    if (!codigo) return;
    resultado.innerHTML = `<p class="hint">Consultando…</p>`;
    try {
      const res = await fetch(`${API}/solicitudes-atencion/${encodeURIComponent(codigo)}`);
      if (!res.ok) {
        resultado.innerHTML = `<p class="hint">No encontramos ninguna solicitud con ese código. Revisa que esté completo.</p>`;
        return;
      }
      const data = await res.json();
      const ESTADOS = {
        recibida: "Recibida", derivada: "Derivada al área correspondiente",
        en_atencion: "En atención", respondida: "Respondida", cerrada: "Cerrada",
      };
      resultado.innerHTML = `
        <p class="hint"><strong>Estado:</strong> ${escaparHtmlPublico(ESTADOS[data.estado] || data.estado)}</p>
        ${data.area ? `<p class="hint"><strong>Área:</strong> ${escaparHtmlPublico(data.area)}</p>` : ""}
      `;
    } catch {
      resultado.innerHTML = `<p class="hint">No pudimos conectar con el servidor. Intenta de nuevo en unos segundos.</p>`;
    }
  });
}

// ── "Justi": nombre de la forma en que el sistema orienta (ProyectoJusticia22.doc
// / robot.txt) -- sin avatar, sin personaje 3D, sin IA generativa: eso
// costaría dinero real y, más importante, esta página documenta reglas que
// el sistema YA sigue hoy (verificables en el código), no promesas de un
// chatbot que no existe. El principio 9 lo dice explícito a propósito.
const PRINCIPIOS_JUSTI = [
  "Busca por texto o por voz, tolerante a errores de tipeo -- no hace falta escribir el nombre oficial exacto.",
  "Nunca inventa una respuesta: si no encuentra algo, lo dice con claridad, en vez de adivinar.",
  "No interpreta resoluciones judiciales ni da asesoría legal -- solo ubica dependencias, servicios y trámites.",
  "Prioriza accesibilidad: alto contraste, texto grande, tema oscuro, lectura en voz alta y velocidad de voz ajustable.",
  "Ofrece atención humana en cualquier momento -- \"Necesito ayuda\", o pedir que te llamen o te escriban.",
  "No guarda tu DNI, tu nombre ni graba tu voz -- el reconocimiento de voz lo procesa tu propio navegador, nunca un servidor.",
  "Todo lo que publica cada área de la Corte pasa por una revisión antes de mostrarse al público.",
  "Cuando un dato lleva mucho tiempo sin actualizarse, el propio sistema lo marca para que alguien lo revise.",
  "Es un sistema, no una persona: \"Justi\" es el nombre que le damos a la forma en que orienta, no un asistente con inteligencia artificial que conversa libremente.",
  "Nunca te deja sin saber cuál es el siguiente paso: si no puede resolverlo, siempre indica a dónde ir o con quién hablar.",
];

function mostrarComoFuncionaJusti() {
  const cont = document.getElementById("resultados");
  const feedback = document.getElementById("feedback-caja");
  document.getElementById("estado-vacio").style.display = "none";
  document.getElementById("panel-estoy-aqui").style.display = "none";
  feedback.innerHTML = "";
  cont.innerHTML = "";
  cont.appendChild(botonVolver());
  const lista = PRINCIPIOS_JUSTI.map((p) => `<li>${escaparHtmlPublico(p)}</li>`).join("");
  cont.insertAdjacentHTML("beforeend", `
    <article class="card">
      <div class="card-top">
        <h2>¿Cómo funciona Justi?</h2>
        <span class="badge servicio">Sobre este sistema</span>
      </div>
      <p class="meta">Justi es el nombre que le dimos a la forma en que Justicia Orienta te guía -- todo lo que ves en esta página (búsqueda, mapa, accesibilidad, atención humana) sigue estas reglas:</p>
      <ol class="meta" style="padding-left:1.2rem;">${lista}</ol>
    </article>
  `);
}
document.getElementById("btn-como-funciona-justi").addEventListener("click", mostrarComoFuncionaJusti);

// ── Retroalimentación ──
function renderFeedback(consultaId) {
  const box = document.getElementById("feedback-caja");
  if (!consultaId) {
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `
    <div class="feedback">
      <p>¿Esto te resultó útil?</p>
      <div class="opciones">
        <button type="button" data-valor="si">🙂 Sí</button>
        <button type="button" data-valor="parcial">😐 Parcialmente</button>
        <button type="button" data-valor="no">🙁 No</button>
      </div>
    </div>
  `;
  box.querySelectorAll("[data-valor]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await fetch(`${API}/satisfaccion/${consultaId}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ valor: btn.dataset.valor }),
        });
      } catch (e) {
        // el agradecimiento se muestra igual; esto es retroalimentación opcional,
        // no bloquea nada si la red falla.
      }
      box.innerHTML = '<div class="feedback"><p class="gracias">Gracias por avisarnos.</p></div>';
    });
  });
}

// Contexto conocido de la sesión: llega por ?sede= o ?dependencia= en la URL.
let sedeContextoId = null;

// El enlace de descarga sigue el mismo contexto de sede que el saludo: si la
// persona llegó por el QR de una sede o de una dependencia, el PDF que se
// lleva es el de esa sede, no el directorio completo de las 25.
function actualizarEnlaceDirectorio() {
  const enlace = document.getElementById("link-directorio-pdf");
  if (!enlace) return;
  enlace.href = sedeContextoId ? `${API}/directorio.pdf?sede_id=${sedeContextoId}` : `${API}/directorio.pdf`;
}

// El indicador de "modo accesible" es de la sesión (contraste/texto/tema),
// no de la búsqueda puntual -- se calcula al momento de cada consulta.
function modoAccesibleActivo() {
  return (
    root.getAttribute("data-contrast") === "alto" ||
    fontStep !== 0 ||
    temaEfectivoEsOscuro() ||
    lspActivo()
  );
}

// Lo último que se buscó: al escribir, la búsqueda sale sola a los 300 ms;
// si después la persona presiona Enter (o el botón Buscar) con el mismo
// texto, no tiene sentido repetirla -- ya está en pantalla y se contaría
// dos veces en las estadísticas.
let ultimaBusqueda = { q: "", viaVoz: false, accesible: false, sede: null };
// Id y hora de la última consulta registrada desde esta pestaña: si la
// siguiente llega pronto (la persona siguió escribiendo), el servidor la
// toma como la misma consulta afinada y no la cuenta dos veces.
let consultaPrevia = { id: null, hora: 0 };
const MS_MISMA_CONSULTA = 10000;

async function buscarYRenderizar(q, opciones = {}) {
  const cont = document.getElementById("resultados");
  const vacio = document.getElementById("estado-vacio");
  const feedback = document.getElementById("feedback-caja");

  if (!q.trim()) {
    ultimaBusqueda = { q: "", viaVoz: false, accesible: false, sede: null };
    cont.innerHTML = "";
    feedback.innerHTML = "";
    vacio.style.display = "block";
    return;
  }
  const actual = {
    q: q.trim().replace(/\s+/g, " ").toLowerCase(),
    viaVoz: Boolean(opciones.viaVoz),
    accesible: modoAccesibleActivo(),
    sede: sedeContextoId || null,
  };
  if (opciones.siCambio &&
      actual.q === ultimaBusqueda.q && actual.viaVoz === ultimaBusqueda.viaVoz &&
      actual.accesible === ultimaBusqueda.accesible && actual.sede === ultimaBusqueda.sede) {
    return;
  }
  ultimaBusqueda = actual;
  vacio.style.display = "none";
  cont.innerHTML = `<p class="hint">Buscando…</p>`;
  feedback.innerHTML = "";
  try {
    const params = new URLSearchParams({ q });
    if (sedeContextoId) params.set("sede_contexto", sedeContextoId);
    if (modoAccesibleActivo()) params.set("modo_accesible", "true");
    if (opciones.viaVoz) params.set("via_voz", "true");
    if (consultaPrevia.id && Date.now() - consultaPrevia.hora < MS_MISMA_CONSULTA) {
      params.set("afina", consultaPrevia.id);
    }

    const res = await fetch(`${API}/buscar?${params.toString()}`);
    const data = await res.json();
    if (data.consulta_id) consultaPrevia = { id: data.consulta_id, hora: Date.now() };
    cont.innerHTML = "";
    cont.appendChild(botonVolver());
    if (data.sede_accesibilidad) {
      cont.appendChild(tarjetaAccesibilidadSede(data.sede_accesibilidad));
    }
    if (data.fallback || data.resultados.length === 0) {
      if (!data.sede_accesibilidad) {
        cont.insertAdjacentHTML("beforeend", `
          <div class="fallback" role="status">
            <strong>${data.mensaje || "No podemos identificar con seguridad lo que buscas. Acércate al módulo de orientación en el ingreso o escribe al canal institucional de atención."}</strong>
          </div>`);
      }
      renderFeedback(data.consulta_id);
      return;
    }
    if (data.senales_perfil && data.senales_perfil.length) {
      cont.appendChild(tarjetaSenalPerfil(data.senales_perfil));
    }
    data.resultados.forEach((dep, i) => {
      const el = tarjeta(dep);
      cont.appendChild(el);
      // Con lengua de señas activada, el primer resultado ya se muestra en
      // señas sin que la persona tenga que buscar el botón.
      if (i === 0 && lspActivo()) alternarLSP(el, dep);
    });
    renderFeedback(data.consulta_id);
  } catch (e) {
    ultimaBusqueda = { q: "", viaVoz: false, accesible: false, sede: null };  // que el reintento sí salga
    cont.innerHTML = "";
    cont.appendChild(botonVolver());
    cont.insertAdjacentHTML("beforeend", `<div class="fallback"><strong>No pudimos conectar con el servidor.</strong> Intenta nuevamente en unos segundos.</div>`);
  }
}

document.getElementById("form-buscar").addEventListener("submit", (e) => {
  e.preventDefault();
  clearTimeout(debounce);
  buscarYRenderizar(document.getElementById("buscar").value, { siCambio: true });
});

const btnLimpiar = document.getElementById("btn-limpiar");
function actualizarBotonLimpiar() {
  btnLimpiar.style.display = document.getElementById("buscar").value ? "" : "none";
}
let debounce;
document.getElementById("buscar").addEventListener("input", (e) => {
  actualizarBotonLimpiar();
  clearTimeout(debounce);
  debounce = setTimeout(() => buscarYRenderizar(e.target.value, { siCambio: true }), 300);
});
btnLimpiar.addEventListener("click", () => {
  const campo = document.getElementById("buscar");
  campo.value = "";
  actualizarBotonLimpiar();
  buscarYRenderizar("");
  campo.focus();
});

// ── Entrada por voz (reconocimiento de habla) ──
(function configurarVoz() {
  const btnVoz = document.getElementById("btn-voz");
  const estado = document.getElementById("voz-estado");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition) {
    btnVoz.disabled = true;
    btnVoz.title = "El reconocimiento de voz no está disponible en este navegador.";
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = "es-PE";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  let escuchando = false;

  recognition.addEventListener("result", (e) => {
    const texto = e.results[0][0].transcript;
    document.getElementById("buscar").value = texto;
    actualizarBotonLimpiar();
    buscarYRenderizar(texto, { viaVoz: true });
    estado.textContent = `Escuché: "${texto}"`;
  });
  recognition.addEventListener("error", (e) => {
    const mensajes = {
      "not-allowed": "Permiso de micrófono denegado.",
      "no-speech": "No se detectó voz, intenta de nuevo.",
      "audio-capture": "No se encontró un micrófono disponible.",
    };
    estado.textContent = mensajes[e.error] || "No se pudo usar el micrófono.";
  });
  recognition.addEventListener("end", () => {
    escuchando = false;
    btnVoz.setAttribute("aria-pressed", "false");
  });

  btnVoz.addEventListener("click", () => {
    if (escuchando) {
      recognition.stop();
      return;
    }
    estado.textContent = "Escuchando…";
    btnVoz.setAttribute("aria-pressed", "true");
    escuchando = true;
    try {
      recognition.start();
    } catch {
      escuchando = false;
      btnVoz.setAttribute("aria-pressed", "false");
    }
  });
})();

// ── Saludo contextual al llegar desde un QR de sede o dependencia
// (?sede=<id> / ?dependencia=<id>) ──
(async function saludoContextual() {
  const params = new URLSearchParams(window.location.search);
  const sedeId = params.get("sede");
  const depId = params.get("dependencia");
  const banner = document.getElementById("banner-contexto");

  if (depId) {
    try {
      const dep = await (await fetch(`${API}/dependencias/${depId}`)).json();
      if (dep && dep.sede) {
        sedeContextoId = dep.sede.id;
        actualizarEnlaceDirectorio();
        banner.textContent = `Estás consultando información de "${dep.nombre}", en ${dep.sede.nombre}.`;
        banner.classList.add("visible");
        const cont = document.getElementById("resultados");
        document.getElementById("estado-vacio").style.display = "none";
        cont.appendChild(tarjeta(dep));
      }
    } catch {
      // sin conexión: la búsqueda normal sigue funcionando igual.
    }
    return;
  }

  if (!sedeId) return;
  try {
    const sedes = await (await fetch(`${API}/sedes`)).json();
    const sede = sedes.find((s) => String(s.id) === sedeId);
    if (!sede) return;
    sedeContextoId = sede.id;
    actualizarEnlaceDirectorio();
    const nombre = /^sede\s/i.test(sede.nombre) ? sede.nombre : `sede ${sede.nombre}`;
    banner.textContent = `Estás consultando información de la ${nombre}. ¿Qué necesitas encontrar?`;
    banner.classList.add("visible");
  } catch {
    // sin conexión al listar sedes: la búsqueda normal sigue funcionando igual.
  }
})();

// ── Accesibilidad (persistida en el navegador del ciudadano) ──
// Factorizado en funciones reusables (antes vivían solo dentro de cada
// listener del toolbar) para que el selector de perfil opcional (más abajo)
// pueda activar las mismas preferencias sin duplicar la lógica de
// localStorage/aria-pressed.
const root = document.documentElement;
let fontStep = parseInt(localStorage.getItem("jo_fontStep") || "0", 10);

function aplicarFontStep(step) {
  fontStep = Math.max(-1, Math.min(3, step));
  root.style.setProperty("--fs", (16 + fontStep * 2.5) + "px");
  localStorage.setItem("jo_fontStep", fontStep);
}
aplicarFontStep(fontStep);

function aplicarContraste(activo) {
  root.setAttribute("data-contrast", activo ? "alto" : "normal");
  localStorage.setItem("jo_contraste", activo ? "alto" : "normal");
  document.getElementById("btn-contraste").setAttribute("aria-pressed", String(activo));
}
aplicarContraste(localStorage.getItem("jo_contraste") === "alto");

// El tema puede venir del sistema (prefers-color-scheme) sin que haya ningún
// atributo explícito todavía -- hay que tenerlo en cuenta como "oscuro
// efectivo", si no, el primer clic en el botón solo confirma el oscuro
// implícito en vez de cambiar a claro.
function temaEfectivoEsOscuro() {
  const attr = root.getAttribute("data-theme");
  if (attr === "dark") return true;
  if (attr === "light") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}
const prefTema = localStorage.getItem("jo_tema");
if (prefTema === "dark" || prefTema === "light") root.setAttribute("data-theme", prefTema);
document.getElementById("btn-tema").setAttribute("aria-pressed", String(temaEfectivoEsOscuro()));

document.getElementById("btn-mas").addEventListener("click", () => aplicarFontStep(fontStep + 1));
document.getElementById("btn-menos").addEventListener("click", () => aplicarFontStep(fontStep - 1));
document.getElementById("btn-contraste").addEventListener("click", () => {
  aplicarContraste(root.getAttribute("data-contrast") !== "alto");
});
document.getElementById("btn-tema").addEventListener("click", (e) => {
  const oscuroAhora = temaEfectivoEsOscuro();
  const nuevo = oscuroAhora ? "light" : "dark";
  root.setAttribute("data-theme", nuevo);
  localStorage.setItem("jo_tema", nuevo);
  e.target.setAttribute("aria-pressed", String(!oscuroAhora));
});

const btnVozLenta = document.getElementById("btn-voz-lenta");
btnVozLenta.setAttribute("aria-pressed", String(localStorage.getItem("jo_vozLenta") === "1"));
btnVozLenta.addEventListener("click", () => {
  const activo = localStorage.getItem("jo_vozLenta") === "1";
  localStorage.setItem("jo_vozLenta", activo ? "0" : "1");
  btnVozLenta.setAttribute("aria-pressed", String(!activo));
});

// "Modo Adulto Mayor" (ProyectoJusticia22.doc): no es una interfaz paralela,
// es la misma interfaz con menos ruido visual y objetivos más grandes --
// texto al máximo del mismo A+ que ya existe, botones más grandes (ver
// [data-modo-mayor] en styles.css) y la fila de "Ejemplos" oculta (son el
// contenido menos esencial de la portada). Las instrucciones ya son
// numeradas y todo ya se puede escuchar, así que esas dos partes del pedido
// del documento no necesitaban cambio alguno.
function aplicarModoMayor(activo) {
  root.setAttribute("data-modo-mayor", activo ? "on" : "off");
  localStorage.setItem("jo_modoMayor", activo ? "1" : "0");
  document.getElementById("btn-modo-mayor").setAttribute("aria-pressed", String(activo));
  if (activo) aplicarFontStep(3);
}
aplicarModoMayor(localStorage.getItem("jo_modoMayor") === "1");
document.getElementById("btn-modo-mayor").addEventListener("click", () => {
  aplicarModoMayor(root.getAttribute("data-modo-mayor") !== "on");
});

(() => {
  let guardado = null;
  try { guardado = localStorage.getItem("jo_lsp"); } catch {}
  aplicarLSP(guardado === "1");
})();
document.getElementById("btn-lsp").addEventListener("click", () => aplicarLSP(!lspActivo()));

// ── Selector de perfil opcional ──
// Mismo espíritu que el "why do you need a court?" de GOV.UK, aplicado a
// accesibilidad: en vez de esperar a que la persona descubra sola qué botón
// del toolbar activar, se le pregunta una vez. Nunca obligatorio -- se
// puede cerrar sin elegir nada, y solo aparece una vez por navegador (no
// tiene sentido pedirle lo mismo a alguien que ya lo contestó la visita
// pasada). Cada opción hace algo real con las preferencias que YA existen
// arriba -- ninguna promete algo que el sistema no tiene todavía.
const PERFILES = [
  {
    etiqueta: "👴 Soy adulto mayor",
    aplicar: () => aplicarModoMayor(true),
    mensaje: "Activé el modo adulto mayor: texto más grande, botones más grandes y menos cosas en pantalla. Puedes desactivarlo cuando quieras desde \"👵 Modo adulto mayor\", arriba.",
  },
  {
    etiqueta: "♿ Necesito accesibilidad",
    aplicar: () => { aplicarContraste(true); aplicarFontStep(1); },
    mensaje: "Activé alto contraste y un texto más grande. Puedes ajustarlos arriba, en cualquier momento.",
  },
  {
    etiqueta: "👁️ Tengo dificultad visual",
    aplicar: () => { aplicarContraste(true); aplicarFontStep(3); },
    mensaje: "Activé alto contraste y el texto más grande disponible. También puedes tocar \"🔊 Escuchar\" en cualquier resultado.",
  },
  {
    etiqueta: "🤟 Soy persona sorda o tengo dificultad auditiva",
    aplicar: () => aplicarLSP(true),
    mensaje: "Activé la lengua de señas: cada respuesta se mostrará en señas, cuando esté disponible, y siempre en texto. Puedes desactivarla arriba, en \"🤟 Lengua de señas\".",
  },
  {
    etiqueta: "🤝 Estoy ayudando a otra persona",
    aplicar: () => {},
    mensaje: "Puedes activar cualquier preferencia de accesibilidad arriba para la persona que acompañas, en cualquier momento.",
  },
  { etiqueta: "💬 Solo quiero consultar", aplicar: () => {}, mensaje: null },
];

function cerrarSelectorPerfil() {
  const panel = document.getElementById("perfil-selector");
  if (panel) panel.remove();
  localStorage.setItem("jo_perfil_visto", "1");
}

if (!localStorage.getItem("jo_perfil_visto")) {
  const chipsPerfil = document.getElementById("chips-perfil");
  PERFILES.forEach((perfil) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = perfil.etiqueta;
    b.addEventListener("click", () => {
      perfil.aplicar();
      cerrarSelectorPerfil();
      if (perfil.mensaje) {
        const feedback = document.getElementById("feedback-caja");
        feedback.innerHTML = `<p class="hint" role="status">${escaparHtmlPublico(perfil.mensaje)}</p>`;
      }
    });
    chipsPerfil.appendChild(b);
  });
  document.getElementById("btn-perfil-cerrar").addEventListener("click", cerrarSelectorPerfil);
} else {
  document.getElementById("perfil-selector")?.remove();
}

cargarSedesParaSelector();
