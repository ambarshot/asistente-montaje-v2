// Vistas de la Fase 3: crear o abrir un proyecto, plantillas de carpetas e importar
// (revisar antes de copiar, copiar y verificar, resultado y continuar lo que quedó a medias).
"use strict";

(function () {
  const { $, api, anunciar, mostrarAviso, ocultarAviso, tamanoLegible, formatoNumero } = window.comun;
  const EJEMPLO = { dia: "2026-11-10", camara: "Sony ILME-FX3", tarjeta: "Tarjeta A" };
  const PAUSA_SONDEO = 300;
  const FALLOS_MAXIMOS = 5;

  const estado = {
    proyecto: null, tipos: [], plantillas: [], origenes: [], modo: "copiar", importacion: null,
    trabajo: null, tipoTrabajo: null, sondeo: null, fallos: 0, editando: null, abridor: null, ultimoCampo: null,
  };

  // ---------- Ayudas ----------
  function elemento(etiqueta, texto, clase) {
    const e = document.createElement(etiqueta);
    if (texto !== undefined) e.textContent = texto;
    if (clase) e.className = clase;
    return e;
  }

  function opcion(valor, texto) {
    const o = elemento("option", texto);
    o.value = valor;
    return o;
  }

  function avisoDe(r, porDefecto) {
    const d = r.datos || {};
    mostrarAviso(d.mensaje || porDefecto, d.detalle || "");
  }

  async function pedirCarpeta() {
    const nativo = window.pywebview && window.pywebview.api && window.pywebview.api.elegir_carpeta;
    if (!nativo) {
      mostrarAviso("Aquí no puedo abrir el selector de carpetas. Escribe la ruta en el campo.", "");
      return null;
    }
    return await window.pywebview.api.elegir_carpeta();
  }

  // ---------- Vistas ----------
  function vistaActual() {
    const v = document.querySelector(".vista:not([hidden])");
    return v ? v.dataset.vista : "proyecto";
  }

  function ver(vista, enfocar = true) {
    for (const v of document.querySelectorAll(".vista")) v.hidden = v.dataset.vista !== vista;
    ocultarAviso();
    history.replaceState(null, "", vista === "suelta" ? "#suelta" : location.pathname);
    if (vista === "proyecto") cargarVistaProyecto();
    if (vista === "preparar" && window.preparar) {
      const tipo = estado.tipos.find((x) => estado.proyecto && x.id === estado.proyecto.tipo);
      window.preparar.entrar(estado.proyecto && { ...estado.proyecto, tipoNombre: tipo ? tipo.nombre : "" });
    }
    if (vista === "voz" && window.voz) window.voz.entrar(estado.proyecto);
    if (vista === "partes" && window.partes) window.partes.entrarPartes(estado.proyecto);
    if (vista === "visionado" && window.partes) window.partes.entrarVisionado(estado.proyecto);
    if (enfocar) {
      const h1 = document.querySelector(`[data-vista="${vista}"] h1`);
      if (h1) h1.focus();
    }
  }

  // ---------- Vista Proyecto ----------
  async function cargarVistaProyecto() {
    const [rt, rp, rr] = await Promise.all([
      api("GET", "/api/tipos"), api("GET", "/api/plantillas"), api("GET", "/api/proyectos/recientes")]);
    if (rt.ok) estado.tipos = rt.datos;
    if (rp.ok) estado.plantillas = rp.datos;
    pintarSelectPlantillas();
    if (!$("nuevo-plantilla").dataset.listo) {
      $("nuevo-plantilla").dataset.listo = "1";
      proponerPlantilla();
    }
    pintarRecientes(rr.ok ? rr.datos : []);
  }

  function pintarSelectPlantillas(elegida) {
    const sel = $("nuevo-plantilla");
    const actual = elegida || sel.value;
    sel.replaceChildren(...estado.plantillas.map((p) => opcion(p.id, p.nombre)));
    if (actual && estado.plantillas.some((p) => p.id === actual)) sel.value = actual;
    pintarArbol();
  }

  // Al elegir el tipo de trabajo se propone su plantilla; se puede cambiar después.
  function proponerPlantilla() {
    const tipo = estado.tipos.find((t) => t.id === $("nuevo-tipo").value);
    const plantilla = tipo && estado.plantillas.find((p) => p.id === tipo.plantilla);
    if (!plantilla) return null;
    $("nuevo-plantilla").value = plantilla.id;
    pintarArbol();
    return plantilla;
  }

  function rellenar(ruta) {
    return String(ruta || "").replace(/\{(dia|camara|tarjeta)\}/g, (_, m) => EJEMPLO[m]);
  }

  function arbol(raiz, rutas) {
    const nodos = {};
    for (const ruta of rutas) {
      let n = nodos;
      for (const parte of ruta.split(/[\\/]/).filter(Boolean)) n = n[parte] = n[parte] || {};
    }
    const lineas = [raiz];
    const pintar = (n, prefijo) => {
      const hijos = Object.keys(n);
      hijos.forEach((h, i) => {
        const ultimo = i === hijos.length - 1;
        lineas.push(`${prefijo}${ultimo ? "└─ " : "├─ "}${h}`);
        pintar(n[h], prefijo + (ultimo ? "   " : "│  "));
      });
    };
    pintar(nodos, "");
    return lineas.join("\n");
  }

  function pintarArbol() {
    const p = estado.plantillas.find((x) => x.id === $("nuevo-plantilla").value);
    if (!p) { $("plantilla-vista").textContent = ""; return; }
    const rutas = ["video", "audio", "foto", "documento"].map((c) => rellenar(p.destinos[c]));
    rutas.push(...p.carpetas, "XML", "Informes");
    $("plantilla-vista").textContent = arbol($("nuevo-nombre").value.trim() || "Proyecto", rutas);
  }

  function pintarRecientes(lista) {
    $("recientes").replaceChildren(...lista.map((r) => {
      const item = elemento("li");
      const boton = elemento("button", r.nombre, "boton boton--secundario");
      boton.type = "button";
      boton.append(" ", elemento("span", r.ruta, "reciente__ruta"));
      boton.addEventListener("click", () => abrirProyecto(r.ruta));
      item.append(boton);
      return item;
    }));
    $("recientes").hidden = lista.length === 0;
    $("recientes-vacio").hidden = lista.length > 0;
  }

  async function crearProyecto(e) {
    e.preventDefault();
    ocultarAviso();
    $("crear-proyecto").disabled = true;
    const r = await api("POST", "/api/proyectos", {
      nombre: $("nuevo-nombre").value.trim(), padre: $("nuevo-padre").value.trim(),
      tipo: $("nuevo-tipo").value, plantilla: $("nuevo-plantilla").value });
    $("crear-proyecto").disabled = false;
    if (!r.ok) { avisoDe(r, "No he podido crear el proyecto."); return; }
    entrarEnProyecto(r.datos);
  }

  async function abrirProyecto(ruta) {
    if (!ruta) return;
    ocultarAviso();
    const r = await api("POST", "/api/proyectos/abrir", { ruta: String(ruta) });
    if (!r.ok) { avisoDe(r, "No he podido abrir ese proyecto."); return; }
    entrarEnProyecto(r.datos);
  }

  // ---------- Vista Importar ----------
  function entrarEnProyecto(datos) {
    estado.proyecto = datos;
    estado.origenes = [];
    estado.importacion = null;
    $("importar-titulo").textContent = `Importar a «${datos.nombre}»`;
    const tipo = estado.tipos.find((t) => t.id === datos.tipo);
    $("importar-datos").textContent =
      `${tipo ? tipo.nombre : datos.tipo}, plantilla «${datos.plantilla}», en ${datos.ruta}`;
    mostrarInicioImportar();
    ver("importar");
    anunciar(datos.pendiente ? `Proyecto «${datos.nombre}» abierto. Hay una importación sin terminar.`
      : `Proyecto «${datos.nombre}» abierto.`);
  }

  function mostrarInicioImportar() {
    for (const id of ["resumen", "trabajo-imp", "hecho"]) $(id).hidden = true;
    $("pendiente").hidden = !(estado.proyecto && estado.proyecto.pendiente);
    $("zona-imp").hidden = false;
    pintarOrigenes();
  }

  async function refrescarProyecto() {
    const r = await api("POST", "/api/proyectos/abrir", { ruta: estado.proyecto.ruta });
    if (r.ok) estado.proyecto = r.datos;
    mostrarInicioImportar();
  }

  function anadirOrigenes(rutas) {
    let nuevas = 0;
    for (const ruta of rutas) {
      const t = String(ruta || "").trim();
      if (t && !estado.origenes.some((o) => o.toLowerCase() === t.toLowerCase())) {
        estado.origenes.push(t);
        nuevas += 1;
      }
    }
    for (const id of ["resumen", "hecho"]) $(id).hidden = true;
    $("zona-imp").hidden = false;
    pintarOrigenes();
    if (nuevas) {
      anunciar(nuevas === 1 ? "Carpeta añadida. Cuando estén todas, pulsa «Revisar antes de copiar»."
        : `${nuevas} carpetas añadidas. Cuando estén todas, pulsa «Revisar antes de copiar».`);
      $("revisar-antes").focus();
    } else {
      anunciar("Esa carpeta ya estaba en la lista.");
    }
  }

  function pintarOrigenes() {
    $("origenes").replaceChildren(...estado.origenes.map((ruta, i) => {
      const item = elemento("li");
      const quitar = elemento("button", "Quitar", "boton boton--texto");
      quitar.type = "button";
      quitar.setAttribute("aria-label", `Quitar ${ruta}`);
      quitar.addEventListener("click", () => quitarOrigen(i));
      item.append(elemento("span", ruta, "origen__ruta"), quitar);
      return item;
    }));
    $("origenes-bloque").hidden = estado.origenes.length === 0;
  }

  function quitarOrigen(i) {
    const [ruta] = estado.origenes.splice(i, 1);
    pintarOrigenes();
    anunciar(`Quitada ${ruta}.`);
    const botones = $("origenes").querySelectorAll("button");
    (botones[Math.min(i, botones.length - 1)] || $("imp-elegir")).focus();
  }

  function pintarModo() {
    estado.modo = document.querySelector('input[name="modo"]:checked').value;
    const dondeEsta = estado.modo === "donde_esta";
    $("aviso-donde-esta").hidden = !dondeEsta;
    $("opciones-copia").hidden = dondeEsta;
    $("copia-fila").hidden = !$("con-copia").checked;
  }

  function revisarAntes() {
    ocultarAviso();
    pintarModo();
    const conCopia = estado.modo === "copiar" && $("con-copia").checked;
    const copia = conCopia ? $("copia-ruta").value.trim() : "";
    if (conCopia && !copia) {
      mostrarAviso("Elige la carpeta de la copia de seguridad o desmarca «Hacer también una copia en otro disco».", "");
      return;
    }
    lanzar("analizar", { tipo: "analizar", origenes: estado.origenes, modo: estado.modo, copia },
      "Revisando el material");
  }

  // ---------- Trabajos (revisar e importar) ----------
  async function lanzar(tipo, cuerpo, titulo) {
    if (estado.trabajo || estado.lanzando) return;  // un doble clic no lanza dos trabajos
    estado.lanzando = true;
    ocultarAviso();
    let r;
    try {
      r = await api("POST", "/api/trabajos", cuerpo);
    } finally {
      estado.lanzando = false;
    }
    if (!r.ok) { avisoDe(r, "No he podido empezar."); return; }
    estado.trabajo = r.datos.id;
    estado.tipoTrabajo = tipo;
    estado.fallos = 0;
    for (const id of ["origenes-bloque", "zona-imp", "resumen", "hecho", "pendiente"]) $(id).hidden = true;
    $("trabajo-imp-titulo").textContent = titulo;
    $("trabajo-imp").hidden = false;
    $("trabajo-imp").dataset.estado = "en_marcha";
    $("cancelar-imp").hidden = false;
    $("cancelar-imp").disabled = false;
    pintarProgreso({ hecho: 0, total: null, texto: "Empezando…" });
    anunciar(`${titulo}…`);
    $("cancelar-imp").focus();
    programar(estado.trabajo);
  }

  function programar(id) {
    estado.sondeo = window.setTimeout(() => consultar(id), PAUSA_SONDEO);
  }

  async function consultar(id) {
    if (estado.trabajo !== id) return;
    const r = await api("GET", `/api/trabajos/${id}`);
    if (estado.trabajo !== id) return;
    if (!r.ok || !r.datos) {
      estado.fallos += 1;
      if (estado.fallos >= FALLOS_MAXIMOS) {
        terminar({ estado: "error", hecho: 0, total: null, texto: "Sin respuesta.",
          error: { mensaje: "He perdido el contacto con el trabajo. Cierra y vuelve a abrir la app: lo ya copiado está verificado.",
                   detalle: `Respuesta ${r.status || "sin conexión"}` } });
        return;
      }
      programar(id);
      return;
    }
    estado.fallos = 0;
    if (r.datos.estado === "en_marcha") {
      pintarProgreso(r.datos);
      programar(id);
    } else {
      terminar(r.datos);
    }
  }

  function pintarProgreso(info) {
    const medidor = $("medidor-imp");
    if (info.total) {
      medidor.max = info.total;
      medidor.value = info.hecho;
    } else {
      medidor.removeAttribute("value");
    }
    $("estado-imp").textContent = info.texto;
  }

  async function cancelar() {
    if (!estado.trabajo) return;
    $("cancelar-imp").disabled = true;
    $("estado-imp").textContent = "Cancelando…";
    await api("POST", `/api/trabajos/${estado.trabajo}/cancelar`);
  }

  async function terminar(info) {
    window.clearTimeout(estado.sondeo);
    const tipo = estado.tipoTrabajo;
    estado.trabajo = null;
    estado.tipoTrabajo = null;
    $("cancelar-imp").hidden = true;
    $("trabajo-imp").hidden = true;
    if (info.estado === "terminado") {
      if (tipo === "analizar") pintarResumen(info);
      else pintarHecho(info);
      return;
    }
    if (tipo === "importar") await refrescarProyecto();
    else mostrarInicioImportar();
    if (info.estado === "cancelado") {
      if (tipo === "importar") {
        anunciar("Copia cancelada. Lo ya copiado está verificado: pulsa «Continuar la importación» cuando quieras.");
        $("continuar").focus();
      } else {
        anunciar("Revisión cancelada. No se ha cambiado nada.");
        $("revisar-antes").focus();
      }
    } else {
      const e = info.error || {};
      mostrarAviso(e.mensaje || "Algo ha fallado. La app sigue funcionando.", e.detalle || "");
    }
  }

  // ---------- Resumen antes de copiar ----------
  function fila(titulo, ...celdas) {
    const tr = elemento("tr");
    const th = elemento("th", titulo);
    th.scope = "row";
    tr.append(th);
    for (const [texto, clase] of celdas) tr.append(elemento("td", texto, clase));
    return tr;
  }

  function lista(idBloque, idLista, textos) {
    $(idLista).replaceChildren(...textos.map((t) => elemento("li", t)));
    $(idBloque).hidden = textos.length === 0;
  }

  function pintarResumen(info) {
    const r = info.resultado;
    estado.importacion = r.importacion;
    const cuentas = [["Vídeos", r.videos], ["Sonidos", r.audios], ["Fotos", r.fotos], ["Documentos", r.documentos],
      ["Para revisar", r.revisar], ["Repetidos (no se copian)", r.repetidos]];
    $("resumen-filas").replaceChildren(...cuentas.filter(([t, n]) => n || t === "Vídeos")
      .map(([t, n]) => fila(t, [formatoNumero.format(n), "num"])));
    const datos = $("resumen-datos");
    datos.replaceChildren();
    const dato = (titulo, valor) => datos.append(elemento("dt", titulo), elemento("dd", valor));
    dato("Cámaras", r.camaras.length ? r.camaras.join(", ") : "Ninguna reconocida");
    dato("Días de rodaje", r.dias.length ? r.dias.join(", ") : "Sin fecha");
    dato(estado.modo === "copiar" ? "A copiar" : "Material", estado.modo === "copiar"
      ? tamanoLegible(r.bytes_a_copiar) : "Se usa donde está, sin copiar");
    lista("resumen-avisos", "resumen-avisos-lista", r.avisos);
    lista("resumen-incidencias", "resumen-incidencias-lista", r.incidencias);

    $("espacio-filas").replaceChildren(...r.espacio.map((e) => fila(e.unidad,
      [tamanoLegible(e.necesario), "num"], [tamanoLegible(e.libre), "num"],
      e.suficiente ? ["✓ Cabe", "cabe"] : ["⚠ No cabe", "no-cabe"])));
    $("espacio").hidden = r.espacio.length === 0;

    const sinSitio = r.espacio.filter((e) => !e.suficiente);
    const copiar = $("copiar");
    copiar.textContent = estado.modo === "copiar" ? "Copiar y verificar" : "Usar el material donde está";
    copiar.disabled = sinSitio.length > 0;
    const razon = sinSitio.map((e) => `No cabe en ${e.unidad} (faltan ${tamanoLegible(e.necesario - e.libre)}).`).join(" ");
    $("copiar-razon").textContent = razon ? `${razon} Libera espacio o elige otro disco y pulsa «Cambiar algo».` : "";
    $("copiar-razon").hidden = !razon;
    $("resumen").hidden = false;
    $("resumen-titulo").focus();
    anunciar(razon ? `Revisión terminada. ${razon}` : "Revisión terminada. Comprueba el resumen y pulsa «Copiar y verificar».");
  }

  function cambiarAlgo() {
    $("resumen").hidden = true;
    mostrarInicioImportar();
    $("revisar-antes").focus();
  }

  function importarAhora() {
    if (estado.importacion === null) return;
    lanzar("importar", { tipo: "importar", importacion: estado.importacion, crear_xml: $("con-xml").checked },
      estado.modo === "copiar" ? "Copiando" : "Creando el XML");
  }

  function continuarImportacion() {
    if (!estado.proyecto || !estado.proyecto.pendiente) return;
    estado.modo = "copiar";
    lanzar("importar", { tipo: "importar", importacion: estado.proyecto.pendiente, crear_xml: true }, "Copiando");
  }

  // ---------- Resultado ----------
  function pintarHecho(info) {
    const r = info.resultado;
    const fallidos = r.fallidos || [];
    estado.proyecto.pendiente = null;
    $("hecho-titulo").textContent = fallidos.length ? "Importación terminada con errores" : "Importación terminada";

    $("hecho-fallidos").hidden = fallidos.length === 0;
    if (fallidos.length) {
      $("hecho-fallidos-titulo").textContent = fallidos.length === 1 ? "1 archivo no se ha podido copiar"
        : `${formatoNumero.format(fallidos.length)} archivos no se han podido copiar`;
      $("hecho-fallidos-lista").replaceChildren(...fallidos.map((f) => {
        const item = elemento("li");
        const linea = elemento("p");
        linea.append(elemento("span", f.archivo, "fallido__archivo"), `: ${f.motivo}`);
        item.append(linea, elemento("p", f.consejo), elemento("p", f.original, "fallido__ruta"));
        return item;
      }));
    }

    const partes = [];
    if (estado.modo === "copiar") {
      partes.push(`✓ ${formatoNumero.format(r.verificados)} archivos copiados y verificados (${tamanoLegible(r.bytes)}).`);
    } else {
      partes.push("✓ Material usado donde está: no se ha copiado nada.");
    }
    if (r.repetidos) partes.push(`${formatoNumero.format(r.repetidos)} repetidos no se han copiado.`);
    partes.push("El material original no se ha modificado.");
    $("hecho-resumen").textContent = partes.join(" ");

    const archivos = $("hecho-archivos");
    archivos.replaceChildren();
    if (r.xml) archivos.append(elemento("dt", "XML para Premiere Pro y DaVinci Resolve"), elemento("dd", r.xml));
    archivos.append(elemento("dt", "Informe"), elemento("dd", r.informe_html));
    $("abrir-xml").hidden = !r.xml;

    const yaContados = fallidos.map((f) => `«${f.archivo}»:`);
    lista("hecho-incidencias", "hecho-incidencias-lista",
      info.incidencias.filter((t) => !yaContados.some((p) => t.startsWith(p))));
    for (const id of ["zona-imp", "origenes-bloque", "resumen", "pendiente"]) $(id).hidden = true;
    $("hecho").hidden = false;
    $("hecho-titulo").focus();
    anunciar(fallidos.length
      ? `Importación terminada con errores: ${$("hecho-fallidos-titulo").textContent}. No formatees la tarjeta.`
      : `Importación terminada. ${partes[0].replace("✓ ", "")}`);
  }

  async function abrir(que) {
    const r = await api("POST", "/api/abrir", { que });
    if (r.ok) anunciar("Abriendo en el Explorador…");
    else avisoDe(r, "No he podido abrirlo.");
  }

  function otraImportacion() {
    estado.origenes = [];
    estado.importacion = null;
    mostrarInicioImportar();
    $("imp-elegir").focus();
  }

  // ---------- Editor de plantillas ----------
  async function abrirPlantillas() {
    estado.abridor = document.activeElement;
    await recargarPlantillas($("nuevo-plantilla").value);
    $("plantillas").showModal();
    $("plantilla-elegida").focus();
  }

  async function recargarPlantillas(elegir) {
    const r = await api("GET", "/api/plantillas");
    if (r.ok) estado.plantillas = r.datos;
    const sel = $("plantilla-elegida");
    sel.replaceChildren(...estado.plantillas.map((p) => opcion(p.id, p.de_serie ? `${p.nombre} (de serie)` : p.nombre)));
    sel.value = estado.plantillas.some((p) => p.id === elegir) ? elegir : estado.plantillas[0].id;
    pintarSelectPlantillas();
    cargarEnEditor();
  }

  function camposDestino() {
    return document.querySelectorAll("#form-plantilla [data-clase]");
  }

  function cargarEnEditor() {
    const p = estado.plantillas.find((x) => x.id === $("plantilla-elegida").value);
    if (!p) return;
    estado.editando = p;
    $("pl-nombre").value = p.nombre;
    for (const campo of camposDestino()) campo.value = p.destinos[campo.dataset.clase] || "";
    $("pl-carpetas").value = p.carpetas.join("\n");
    $("plantilla-tipo").textContent = p.de_serie
      ? "Viene con la app: si la cambias, se guarda como una plantilla tuya." : "Plantilla tuya.";
    $("pl-borrar").disabled = p.de_serie;
    $("pl-errores").hidden = true;
    pintarEjemplo();
  }

  function datosEditor() {
    const destinos = {};
    for (const campo of camposDestino()) destinos[campo.dataset.clase] = campo.value.trim();
    return { nombre: $("pl-nombre").value.trim(), destinos,
             carpetas: $("pl-carpetas").value.split("\n").map((s) => s.trim()).filter(Boolean) };
  }

  function pintarEjemplo() {
    const d = datosEditor();
    const ejemplos = [["video", "C0001.MP4"], ["audio", "ZOOM0001.WAV"], ["foto", "IMG_0001.JPG"],
      ["documento", "parte de script.xlsx"]];
    $("pl-vista").textContent = ["Ejemplo:", ...ejemplos.map(([c, archivo]) => `${rellenar(d.destinos[c])}/${archivo}`)]
      .join("\n");
  }

  async function guardarPlantilla(duplicar) {
    const datos = datosEditor();
    if (duplicar) datos.nombre = `${datos.nombre} (copia)`;
    else if (!estado.editando.de_serie) datos.id = estado.editando.id;
    const r = await api("POST", "/api/plantillas", datos);
    if (!r.ok) {
      const d = r.datos || {};
      $("pl-errores").textContent = (d.errores || [d.mensaje || "No he podido guardar la plantilla."]).join(" ");
      $("pl-errores").hidden = false;
      return;
    }
    await recargarPlantillas(r.datos.id);
    anunciar(`Plantilla «${r.datos.nombre}» guardada.`);
    $("plantilla-elegida").focus();
  }

  async function borrarPlantilla() {
    const p = estado.editando;
    if (!p || p.de_serie) return;
    const r = await api("DELETE", `/api/plantillas/${encodeURIComponent(p.id)}`);
    if (!r.ok) { $("pl-errores").textContent = (r.datos && r.datos.mensaje) || "No he podido borrarla."; $("pl-errores").hidden = false; return; }
    await recargarPlantillas();
    anunciar(`Plantilla «${p.nombre}» borrada.`);
    $("plantilla-elegida").focus();
  }

  function insertarMarcador(marcador) {
    const campo = estado.ultimoCampo || $("pl-video");
    const inicio = campo.selectionStart ?? campo.value.length;
    const fin = campo.selectionEnd ?? campo.value.length;
    campo.value = campo.value.slice(0, inicio) + marcador + campo.value.slice(fin);
    campo.focus();
    campo.setSelectionRange(inicio + marcador.length, inicio + marcador.length);
    pintarEjemplo();
  }

  // ---------- Carpetas soltadas sobre la ventana ----------
  function recibirCarpetas(rutas) {
    const lista = (Array.isArray(rutas) ? rutas : [rutas]).map(String).filter(Boolean);
    if (!lista.length) { window.asistente.soltadoSinRuta(); return; }
    const vista = vistaActual();
    if (vista === "suelta") { window.asistente.recibirCarpeta(lista[0], lista.length - 1); return; }
    // Con una copia o una preparación en marcha no se cambia de proyecto ni se añade nada.
    if (estado.trabajo || (window.preparar && window.preparar.ocupado())) {
      anunciar("Espera a que termine el trabajo en marcha o cancélalo.");
      return;
    }
    if (vista === "importar") { anadirOrigenes(lista); return; }
    if (vista === "preparar") {
      anunciar("Para añadir material, pulsa «Importar más material».");
      return;
    }
    abrirProyecto(lista[0]);  // en la vista Proyecto, soltar una carpeta de proyecto la abre
  }

  // ---------- Enlaces ----------
  for (const boton of document.querySelectorAll("[data-ir]")) {
    boton.addEventListener("click", () => {
      if (estado.trabajo || (window.preparar && window.preparar.ocupado())) {
        anunciar("Espera a que termine el trabajo en marcha o cancélalo.");
        return;
      }
      ver(boton.dataset.ir);
    });
  }
  $("form-nuevo").addEventListener("submit", crearProyecto);
  $("nuevo-tipo").addEventListener("change", () => {
    const p = proponerPlantilla();
    if (p) anunciar(`Carpetas propuestas: «${p.nombre}». Puedes cambiarlas.`);
  });
  $("nuevo-plantilla").addEventListener("change", pintarArbol);
  $("nuevo-nombre").addEventListener("input", pintarArbol);
  $("nuevo-elegir").addEventListener("click", async () => {
    const ruta = await pedirCarpeta();
    if (ruta) { $("nuevo-padre").value = ruta; $("nuevo-padre").focus(); }
    else if (!window.pywebview) $("nuevo-padre").focus();
  });
  $("abrir-otro").addEventListener("click", async () => abrirProyecto(await pedirCarpeta()));
  $("abrir-plantillas").addEventListener("click", abrirPlantillas);

  $("abrir-proyecto").addEventListener("click", () => abrir("proyecto"));
  $("continuar").addEventListener("click", continuarImportacion);
  $("imp-elegir").addEventListener("click", async () => {
    const ruta = await pedirCarpeta();
    if (ruta) anadirOrigenes([ruta]);
  });
  for (const radio of document.querySelectorAll('input[name="modo"]')) radio.addEventListener("change", pintarModo);
  $("con-copia").addEventListener("change", () => {
    pintarModo();
    if ($("con-copia").checked) $("copia-ruta").focus();
  });
  $("copia-elegir").addEventListener("click", async () => {
    const ruta = await pedirCarpeta();
    if (ruta) $("copia-ruta").value = ruta;
  });
  $("revisar-antes").addEventListener("click", revisarAntes);
  $("copiar").addEventListener("click", importarAhora);
  $("cambiar").addEventListener("click", cambiarAlgo);
  $("cancelar-imp").addEventListener("click", cancelar);
  $("ver-informe").addEventListener("click", () => abrir("informe"));
  $("abrir-xml").addEventListener("click", () => abrir("xml"));
  $("otra-importacion").addEventListener("click", otraImportacion);

  $("plantilla-elegida").addEventListener("change", cargarEnEditor);
  $("form-plantilla").addEventListener("input", pintarEjemplo);
  $("form-plantilla").addEventListener("submit", (e) => { e.preventDefault(); guardarPlantilla(false); });
  for (const campo of camposDestino()) campo.addEventListener("focus", () => { estado.ultimoCampo = campo; });
  for (const boton of document.querySelectorAll("[data-marcador]")) {
    boton.addEventListener("click", () => insertarMarcador(boton.dataset.marcador));
  }
  $("pl-guardar").addEventListener("click", () => guardarPlantilla(false));
  $("pl-duplicar").addEventListener("click", () => guardarPlantilla(true));
  $("pl-borrar").addEventListener("click", borrarPlantilla);
  $("pl-cerrar").addEventListener("click", () => $("plantillas").close());
  $("plantillas").addEventListener("close", () => {
    pintarSelectPlantillas($("plantilla-elegida").value);
    if (estado.abridor) estado.abridor.focus();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && estado.trabajo && !document.querySelector("dialog[open]")) {
      e.preventDefault();
      cancelar();
    }
  });

  window.asistente.recibirCarpetas = recibirCarpetas;
  ver(location.hash === "#suelta" ? "suelta" : "proyecto", false);
})();
