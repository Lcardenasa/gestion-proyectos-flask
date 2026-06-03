
function formatearFecha(fecha) {

    if (!fecha) return "-";

    try {

        const f = new Date(fecha);

        if (isNaN(f.getTime())) {
            return fecha;
        }

        return f.toLocaleDateString('es-PE', {
            day: '2-digit',
            month: 'short',
            year: 'numeric'
        });

    } catch (e) {
        return fecha;
    }
}


let proyectos=[], cronogramas=[], presupuestos=[];
let cronogramaActual=null, presupuestoActual=null;

const api = async (url,opt={})=>{
  const r=await fetch(url,opt);
  const d=await r.json().catch(()=>({error:"Respuesta inválida"}));
  if(!r.ok) throw new Error(d.error||"Error API");
  return d;
};
const money=(v,m="USD")=>`${m} ${Number(v||0).toLocaleString("es-PE",{minimumFractionDigits:2,maximumFractionDigits:2})}`;
const show=(id)=>{
  document.querySelectorAll(".view").forEach(v=>v.classList.remove("active"));
  document.getElementById(id).classList.add("active");
  document.querySelectorAll(".nav-item,.tab").forEach(x=>x.classList.remove("active"));
  document.querySelectorAll(`[data-view="${id}"]`).forEach(x=>x.classList.add("active"));
  if(id==="registro") cargarProyectos();
  if(id==="cronograma") cargarCronogramas();
  if(id==="presupuesto") cargarPresupuestos();
  if(id==="documentos") cargarDocumentos();
};

function openModal(id){document.getElementById(id).style.display="flex"}
function closeModal(id){document.getElementById(id).style.display="none"}

async function cargarProyectos(){
  proyectos=await api("/api/proyectos");
  renderProyectos();
  cargarSelectProyectos();
}
function getQuarterProyecto(fecha){
  if(!fecha) return "";
  const f = new Date(fecha);
  if(isNaN(f.getTime())) return "";
  const m = f.getMonth() + 1;
  if(m >= 1 && m <= 3) return "Q1";
  if(m >= 4 && m <= 6) return "Q2";
  if(m >= 7 && m <= 9) return "Q3";
  return "Q4";
}

function getAnioProyecto(fecha){
  if(!fecha) return "";
  const f = new Date(fecha);
  if(isNaN(f.getTime())) return "";
  return String(f.getFullYear());
}

function cargarFiltroAniosProyectos(){
  const sel = document.getElementById("filtro-anio-proyectos");
  if(!sel) return;

  const seleccionado = sel.value;
  const anios = [...new Set(proyectos.map(p => getAnioProyecto(p.fecha_asignacion)).filter(Boolean))].sort().reverse();

  sel.innerHTML = `<option value="">Todos los años</option>` + anios.map(a => `<option value="${a}">${a}</option>`).join("");
  if(seleccionado && anios.includes(seleccionado)) sel.value = seleccionado;
}

function proyectosFiltradosPorPeriodo(){
  const q = document.getElementById("filtro-q-proyectos")?.value || "";
  const anio = document.getElementById("filtro-anio-proyectos")?.value || "";

  return proyectos.filter(p => {
    const pq = getQuarterProyecto(p.fecha_asignacion);
    const pa = getAnioProyecto(p.fecha_asignacion);

    const okQ = !q || pq === q;
    const okA = !anio || pa === anio;

    return okQ && okA;
  });
}

function renderProyectos(){
  cargarFiltroAniosProyectos();

  const data = proyectosFiltradosPorPeriodo();

  const total = data.length;
  const costo = data.reduce((s,p)=>s+Number(p.costo_total||0),0);
  const avance = total ? Math.round(data.reduce((s,p)=>s+Number(p.avance||0),0)/total) : 0;
  const facturados = data.filter(p=>p.factura && p.factura !== "Pendiente").length;

  const rentables = data.filter(p => Number(p.precio_sin_igv || 0) > Number(p.costo_total || 0)).length;
  const ejecucion = data.filter(p => Number(p.avance || 0) > 0 && Number(p.avance || 0) < 100).length;
  const cerrados = data.filter(p => Number(p.avance || 0) >= 100).length;

  const proyectoMasRentable = [...data]
    .map(p => ({
      ...p,
      rentabilidad: Number(p.precio_sin_igv || 0) - Number(p.costo_total || 0)
    }))
    .sort((a,b) => b.rentabilidad - a.rentabilidad)[0];

  document.getElementById("registro-kpis").innerHTML = `
    <div class="card kpi"><span>Total proyectos</span><strong>${total}</strong></div>
    <div class="card kpi"><span>Costo total</span><strong class="positive">${money(costo,"USD")}</strong></div>
    <div class="card kpi"><span>Avance promedio</span><strong>${avance}%</strong></div>
    <div class="card kpi"><span>Facturados</span><strong>${facturados}</strong></div>
  `;

  const extra = document.getElementById("registro-kpis-extra");
  if(extra){
    extra.innerHTML = `
      <div class="card kpi"><span>Proyectos rentables</span><strong class="positive">${rentables}</strong></div>
      <div class="card kpi"><span>En ejecución</span><strong>${ejecucion}</strong></div>
      <div class="card kpi"><span>Proyectos cerrados</span><strong>${cerrados}</strong></div>
      <div class="card kpi">
        <span>Proyecto más rentable</span>
        <strong>${proyectoMasRentable ? (proyectoMasRentable.numero_op || "-") : "-"}</strong>
        <small>${proyectoMasRentable ? money(proyectoMasRentable.rentabilidad, proyectoMasRentable.moneda || "USD") : "Sin datos"}</small>
      </div>
    `;
  }

  document.getElementById("proyectos-body").innerHTML = data.map(p=>`
    <tr>
      <td><strong style="color:#2563eb">${p.numero_op||"-"}</strong></td>
      <td>${p.nombre||"-"}</td>
      <td>${p.cliente||"-"}</td>
      <td>${p.tipo_cliente||"-"}</td>
      <td>${p.tipo_proyecto||"-"}</td>
      <td>${p.moneda||"USD"}</td>
      <td>${money(p.costo_estimado,p.moneda)}</td>
      <td>${money(p.precio_sin_igv,p.moneda)}</td>
      <td><strong>${money(p.costo_total,p.moneda)}</strong></td>
      <td>${Number(p.avance||0)}%</td>
      <td>${formatearFecha(p.fecha_cierre)||"-"}</td>
      <td class="actions">
        <button class="btn btn-primary" onclick="show('cronograma')">Cronograma</button>
        <button class="btn" onclick="abrirCostos(${p.id})">Costos</button>
        <button class="btn" onclick="editarProyecto(${p.id})">Editar</button>
        <button class="btn btn-danger" onclick="eliminarProyecto(${p.id})">Eliminar</button>
      </td>
    </tr>`).join("") || `<tr><td colspan="12" style="text-align:center;color:#64748b">No hay proyectos registrados para el periodo seleccionado.</td></tr>`;
}
function cargarSelectProyectos(){
  const opts = `<option value="">Seleccionar proyecto / OP...</option>` + proyectos.map(p=>`<option value="${p.id}">${p.numero_op||"OP"} - ${p.nombre}</option>`).join("");
  ["cron-proyecto","pres-proyecto","doc-proyecto"].forEach(id=>{const el=document.getElementById(id); if(el) el.innerHTML=opts;});
}
async function guardarProyecto(){
  const data={
    nombre:document.getElementById("p-nombre").value,
    cliente:document.getElementById("p-cliente").value,
    ruc:document.getElementById("p-ruc").value,
    comercial:document.getElementById("p-comercial").value,
    numero_op:document.getElementById("p-op").value,
    tipo_cliente:document.getElementById("p-tipo").value,
    tipo_proyecto:document.getElementById("p-tipo-proyecto").value,
    moneda:document.getElementById("p-moneda").value,
    costo_estimado:document.getElementById("p-estimado").value,
    precio_sin_igv:document.getElementById("p-precio").value,
    fecha_asignacion:document.getElementById("p-fecha").value,
    contacto:document.getElementById("p-contacto").value,
    descripcion:document.getElementById("p-desc").value
  };
  await api("/api/proyectos",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  document.querySelectorAll("#modal-proyecto input,#modal-proyecto textarea").forEach(i=>i.value="");
  closeModal("modal-proyecto");
  await cargarProyectos();
}
async function eliminarProyecto(id){
  if(!confirm("¿Eliminar proyecto y toda su información asociada?")) return;
  await api(`/api/proyectos/${id}`,{method:"DELETE"});
  await cargarProyectos();
}

async function cargarCronogramas(){
  await cargarProyectos();
  cronogramas=await api("/api/cronogramas");
  renderListaCronogramas();
  if(!cronogramaActual && cronogramas.length) cronogramaActual=cronogramas[0].id;
  if(cronogramaActual) abrirCronograma(cronogramaActual);
}
function renderListaCronogramas(){
  const filtro = (document.getElementById("cron-search")?.value || "").toLowerCase();

  const data = cronogramas.filter(c => {
    const texto = `${c.numero_op || ""} ${c.nombre || ""} ${c.proyecto || ""} ${c.cliente || ""}`.toLowerCase();
    return !filtro || texto.includes(filtro);
  });

  document.getElementById("cron-list").innerHTML = data.map(c => `
    <div class="item-card cronograma-card ${c.id===cronogramaActual?'active':''}" onclick="abrirCronograma(${c.id})">
      <strong>${c.numero_op || "-"}</strong>
      <small>
        ${c.nombre || "-"}<br>
        ${c.proyecto || "-"}<br>
        Cliente: ${c.cliente || "-"}<br>
        ${c.avance || 0}% · Cierre: ${c.fecha_cierre || "-"}
      </small>
      <div style="margin-top:8px">
        <button class="btn btn-danger" onclick="event.stopPropagation(); eliminarCronograma(${c.id})">Eliminar</button>
      </div>
    </div>
  `).join("") || `<div class="card" style="color:#64748b;text-align:center">No hay cronogramas que coincidan con la búsqueda.</div>`;
}
async function crearCronograma(){
  const data={proyecto_id:document.getElementById("cron-proyecto").value,nombre:document.getElementById("cron-nombre").value,descripcion:document.getElementById("cron-desc").value};
  const r=await api("/api/cronogramas",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  cronogramaActual=r.id; closeModal("modal-cronograma"); await cargarCronogramas();
}
async function abrirCronograma(id){
  cronogramaActual = id;
  const d = await api(`/api/cronogramas/${id}`);
  renderListaCronogramas();

  document.getElementById("cron-title").innerHTML = `📅 ${d.cronograma.numero_op} - ${d.cronograma.nombre}`;
  document.getElementById("cron-sub").textContent = `${d.cronograma.proyecto} · Avance: ${d.cronograma.avance || 0}%`;

  const acciones = `
    <div style="margin:12px 0;display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;">
      <button class="btn btn-success" onclick="agregarActividadCronograma()">➕ Nueva Actividad/Subactividad</button>
      <button class="btn" onclick="abrirCronograma(cronogramaActual)">🔄 Actualizar</button>
    </div>
    <div class="budget-help">
      Puedes editar actividades y subactividades. Las actividades superiores mantienen el avance calculado automáticamente.
    </div>
  `;

  const rows = d.actividades.map(a => {
    const esResumen = Number(a.es_resumen || 0) === 1;
    const indent = Number(a.nivel || 0) * 18;

    return `
      <tr class="${esResumen ? 'cron-summary-row' : 'cron-child-row'}">
        <td><input class="table-input-mini" value="${a.item || ''}" onchange="guardarActividadCampo(${a.id}, 'item', this.value)"></td>

        <td style="padding-left:${indent + 12}px">
          <textarea class="cron-textarea ${esResumen ? 'cron-summary-input' : ''}" onchange="guardarActividadCampo(${a.id}, 'actividad', this.value)">${a.actividad || ''}</textarea>
        </td>

        <td><input class="table-input" value="${a.responsable || ''}" onchange="guardarActividadCampo(${a.id}, 'responsable', this.value)"></td>

        <td><input class="table-input-date" type="date" value="${fechaInput(a.fecha_inicio)}" onchange="guardarActividadCampo(${a.id}, 'fecha_inicio', this.value)"></td>

        <td><input class="table-input-date" type="date" value="${fechaInput(a.fecha_fin)}" onchange="guardarActividadCampo(${a.id}, 'fecha_fin', this.value)"></td>

        <td>
          ${esResumen
            ? `<span class="badge" title="Actividad superior calculada automáticamente">${a.avance || 0}% AUTO</span>`
            : `<input class="table-input-mini" type="number" min="0" max="100" value="${a.avance || 0}" onchange="guardarActividadCampo(${a.id}, 'avance', this.value)">`
          }
        </td>

        <td><input class="table-input-mini" value="${a.dependencias || ''}" onchange="guardarActividadCampo(${a.id}, 'dependencias', this.value)"></td>

        <td>
          <div class="gantt-bar">
            <div class="gantt-fill" style="width:${a.avance || 0}%">${a.avance || 0}%</div>
          </div>
        </td>

        <td>
          <button class="btn btn-danger" onclick="eliminarActividadCronograma(${a.id})">🗑️</button>
        </td>
      </tr>
    `;
  }).join("");

  document.getElementById("cron-body").innerHTML =
    rows || `<tr><td colspan="9" style="text-align:center;color:#64748b">Importa un Excel o agrega actividades manualmente.</td></tr>`;

  if (!document.getElementById("cron-actions-editables")) {
    const importBox = document.querySelector("#cronograma .import-box");
    if (importBox) {
      const div = document.createElement("div");
      div.id = "cron-actions-editables";
      div.innerHTML = acciones;
      importBox.insertAdjacentElement("afterend", div);
    }
  } else {
    document.getElementById("cron-actions-editables").innerHTML = acciones;
  }
}
async function importarCronograma(){
  if(!cronogramaActual) return alert("Selecciona o crea un cronograma.");
  const f=document.getElementById("cron-file").files[0];
  if(!f) return alert("Selecciona archivo.");
  const fd=new FormData(); fd.append("file",f);
  const r=await api(`/api/cronogramas/${cronogramaActual}/import`,{method:"POST",body:fd});
  alert(`Actividades importadas: ${r.actividades_importadas}`);
  await cargarCronogramas();
}
async function guardarAvance(id,avance){
  await api(`/api/actividades/${id}/avance`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({avance})});
  await abrirCronograma(cronogramaActual); await cargarProyectos();
}
async function eliminarCronograma(id){
  if(!confirm("¿Eliminar cronograma?")) return;
  await api(`/api/cronogramas/${id}`,{method:"DELETE"});
  cronogramaActual=null; await cargarCronogramas(); await cargarProyectos();
}

async function cargarPresupuestos(){
  await cargarProyectos();
  presupuestos=await api("/api/presupuestos");
  renderListaPresupuestos();
  if(!presupuestoActual && presupuestos.length) presupuestoActual=presupuestos[0].id;
  if(presupuestoActual) abrirPresupuesto(presupuestoActual);
}
function renderListaPresupuestos(){
  document.getElementById("pres-list").innerHTML=presupuestos.map(p=>`
    <div class="item-card ${p.id===presupuestoActual?'active':''}" onclick="abrirPresupuesto(${p.id})">
      <strong>${p.numero_op||"-"}</strong>
      <small>${p.nombre}<br>${p.proyecto}<br>${p.partidas||0} partidas · Total: ${money(p.total,p.moneda)}</small>
      <div style="margin-top:8px"><button class="btn btn-danger" onclick="event.stopPropagation(); eliminarPresupuesto(${p.id})">Eliminar</button></div>
    </div>`).join("") || `<div class="card" style="color:#64748b;text-align:center">No hay presupuestos.</div>`;
}
async function crearPresupuesto(){
  const data={proyecto_id:document.getElementById("pres-proyecto").value,nombre:document.getElementById("pres-nombre").value,descripcion:document.getElementById("pres-desc").value,moneda:document.getElementById("pres-moneda").value};
  const r=await api("/api/presupuestos",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  presupuestoActual=r.id; closeModal("modal-presupuesto"); await cargarPresupuestos();
}
async function abrirPresupuesto(id){
  presupuestoActual = id;
  const d = await api(`/api/presupuestos/${id}`);
  renderListaPresupuestos();

  document.getElementById("pres-title").innerHTML = `💵 ${d.presupuesto.numero_op} - ${d.presupuesto.nombre}`;
  document.getElementById("pres-sub").textContent = `${d.presupuesto.proyecto} · Total: ${money(d.total, d.presupuesto.moneda)}`;

  const btnNueva = `
    <div style="margin:12px 0;display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;">
      <button class="btn btn-success" onclick="agregarFilaPresupuesto()">➕ Nueva Subpartida</button>
      <button class="btn btn-primary" onclick="duplicarPresupuestoActual()">📋 Duplicar Presupuesto</button>
      <button class="btn" onclick="abrirPresupuesto(presupuestoActual)">🔄 Actualizar</button>
    </div>
    <div class="budget-help">
      Las filas grises son <strong>partidas principales/categorías</strong>. Su costo se calcula automáticamente sumando sus subpartidas.
    </div>
  `;

  const partidas = d.partidas || [];

  // Agrupar por categoría y respetar el orden de aparición del Excel.
  const grupos = [];
  const map = {};

  partidas.forEach(p => {
    const cat = p.categoria || "General";
    if (!map[cat]) {
      map[cat] = {
        categoria: cat,
        partidas: [],
        estimado: 0,
        real: 0,
        moneda: p.moneda || d.presupuesto.moneda || "USD",
        orden: Number(p.orden || 999999)
      };
      grupos.push(map[cat]);
    }

    map[cat].partidas.push(p);
    map[cat].estimado += Number(p.costo_estimado || 0);
    map[cat].real += Number(p.costo_real || 0);
    map[cat].orden = Math.min(map[cat].orden, Number(p.orden || 999999));
  });

  grupos.sort((a,b) => a.orden - b.orden);

  const rows = grupos.map(g => {
    const ahorroGrupo = g.estimado - g.real;

    const parentRow = `
      <tr class="budget-category-row">
        <td colspan="6">
          📁 <strong>${g.categoria}</strong>
          <span class="budget-category-count">${g.partidas.length} subpartida(s)</span>
        </td>
        <td><strong>${money(g.estimado, g.moneda)}</strong></td>
        <td><strong>${money(g.real, g.moneda)}</strong></td>
        <td class="${ahorroGrupo >= 0 ? 'positive' : 'negative'}"><strong>${money(ahorroGrupo, g.moneda)}</strong></td>
        <td>
          <button class="btn btn-success" onclick="agregarSubpartidaCategoria('${String(g.categoria).replace(/'/g, "\'")}')">➕</button>
        </td>
      </tr>
    `;

    const childRows = g.partidas
      .sort((a,b) => Number(a.orden || 999999) - Number(b.orden || 999999))
      .map(p => {
        const ahorro = Number(p.costo_estimado || 0) - Number(p.costo_real || 0);
        return `
          <tr class="budget-child-row">
            <td><input class="table-input-mini" value="${p.item || ''}" onchange="guardarPartida(${p.id}, 'item', this.value)"></td>
            <td><input class="table-input" value="${p.categoria || ''}" onchange="guardarPartidaYRecargar(${p.id}, 'categoria', this.value)"></td>
            <td><textarea class="table-textarea" onchange="guardarPartida(${p.id}, 'descripcion', this.value)">${p.descripcion || p.partida || ''}</textarea></td>
            <td><input class="table-input" value="${p.proveedor || ''}" onchange="guardarPartida(${p.id}, 'proveedor', this.value)"></td>
            <td><input class="table-input-mini" value="${p.oc || ''}" onchange="guardarPartida(${p.id}, 'oc', this.value)"></td>
            <td><input class="table-input-mini" type="number" step="0.01" value="${p.cantidad || 0}" onchange="guardarPartida(${p.id}, 'cantidad', this.value)"></td>
            <td><input class="table-input-money" type="number" step="0.01" value="${p.costo_estimado || 0}" onchange="guardarPartidaYRecargar(${p.id}, 'costo_estimado', this.value)"></td>
            <td><input class="table-input-money" type="number" step="0.01" value="${p.costo_real || 0}" onchange="guardarPartidaYRecargar(${p.id}, 'costo_real', this.value)"></td>
            <td class="${ahorro >= 0 ? 'positive' : 'negative'}">${money(ahorro, p.moneda)}</td>
            <td><button class="btn btn-danger" onclick="eliminarPartida(${p.id})">🗑️</button></td>
          </tr>
        `;
      }).join("");

    return parentRow + childRows;
  }).join("");

  document.getElementById("pres-body").innerHTML =
    rows || `<tr><td colspan="10" style="text-align:center;color:#64748b">No hay partidas. Usa “Nueva Subpartida” o importa un Excel.</td></tr>`;

  if (!document.getElementById("pres-actions-editables")) {
    const importBox = document.querySelector("#presupuesto .import-box");
    if (importBox) {
      const div = document.createElement("div");
      div.id = "pres-actions-editables";
      div.innerHTML = btnNueva;
      importBox.insertAdjacentElement("afterend", div);
    }
  } else {
    document.getElementById("pres-actions-editables").innerHTML = btnNueva;
  }
}
async function importarPresupuesto(){
  if(!presupuestoActual) return alert("Selecciona o crea un presupuesto.");
  const f=document.getElementById("pres-file").files[0];
  if(!f) return alert("Selecciona archivo.");
  const fd=new FormData(); fd.append("file",f);
  const r=await api(`/api/presupuestos/${presupuestoActual}/import`,{method:"POST",body:fd});
  alert(`Partidas importadas: ${r.partidas_importadas}`);
  await cargarPresupuestos(); await cargarProyectos();
}
async function eliminarPresupuesto(id){
  if(!confirm("¿Eliminar presupuesto y partidas?")) return;
  await api(`/api/presupuestos/${id}`,{method:"DELETE"});
  presupuestoActual=null; await cargarPresupuestos(); await cargarProyectos();
}
async function guardarOC(id){
  await api(`/api/presupuesto_partidas/${id}/oc`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({oc:document.getElementById(`oc-${id}`).value})});
  alert("OC guardada.");
}
async function abrirCostos(proyectoId){
  const d = await api(`/api/proyectos/${proyectoId}/costos_resumen`);
  const m = d.proyecto.moneda || "USD";

  const precioSinIgv = Number(d.proyecto.precio_sin_igv || 0);
  const costoReal = Number(d.totales.costo_real || 0);
  const costoEstimado = Number(d.totales.costo_estimado || 0);
  const ahorro = Number(d.totales.ahorro || 0);

  const rentabilidad = precioSinIgv - costoReal;
  const margen = precioSinIgv > 0 ? (rentabilidad / precioSinIgv) * 100 : 0;

  document.getElementById("cost-content").innerHTML = `
    <div class="grid-kpi">
      <div class="card kpi">
        <span>Costo estimado</span>
        <strong>${money(costoEstimado, m)}</strong>
      </div>

      <div class="card kpi">
        <span>Costo real</span>
        <strong>${money(costoReal, m)}</strong>
      </div>

      <div class="card kpi">
        <span>Ahorro</span>
        <strong class="${ahorro >= 0 ? 'positive' : 'negative'}">${money(ahorro, m)}</strong>
      </div>

      <div class="card kpi">
        <span>Rentabilidad</span>
        <strong class="${rentabilidad >= 0 ? 'positive' : 'negative'}">${money(rentabilidad, m)}</strong>
        <small>${margen.toFixed(2)}% margen</small>
      </div>
    </div>

    <div class="grid-kpi">
      <div class="card kpi">
        <span>Precio sin IGV</span>
        <strong>${money(precioSinIgv, m)}</strong>
      </div>

      <div class="card kpi">
        <span>Proyecto</span>
        <strong>${d.proyecto.numero_op || ""}</strong>
      </div>
    </div>

    <h3>Resumen por categoría</h3><br>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Categoría</th>
            <th>Partidas</th>
            <th>Estimado</th>
            <th>Real</th>
            <th>Ahorro</th>
          </tr>
        </thead>
        <tbody>
          ${(d.categorias || []).map(c => `
            <tr>
              <td>${c.categoria || "-"}</td>
              <td>${c.partidas || 0}</td>
              <td>${money(c.costo_estimado, m)}</td>
              <td>${money(c.costo_real, m)}</td>
              <td class="${Number(c.ahorro || 0) >= 0 ? 'positive' : 'negative'}">${money(c.ahorro, m)}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;

  openModal("modal-costos");
}

document.addEventListener("DOMContentLoaded",()=>cargarProyectos());


let documentos = [];

async function cargarDocumentos(){
  await cargarProyectos();

  cargarSelectDocumentos();

  const filtro = document.getElementById("doc-filter-proyecto")?.value || "";
  const url = filtro ? `/api/documentos?proyecto_id=${filtro}` : "/api/documentos";

  documentos = await api(url);
  renderDocumentos();
}

function cargarSelectDocumentos(){
  const optsAll = `<option value="">Seleccionar OP para visualizar...</option>` +
    proyectos.map(p=>`<option value="${p.id}">${p.numero_op||"OP"} - ${p.nombre}</option>`).join("");

  const optsModal = `<option value="">Seleccionar proyecto / OP...</option>` +
    proyectos.map(p=>`<option value="${p.id}">${p.numero_op||"OP"} - ${p.nombre}</option>`).join("");

  const filter = document.getElementById("doc-filter-proyecto");
  const modal = document.getElementById("doc-proyecto");

  if(filter){
    const selected = filter.value;
    filter.innerHTML = optsAll;
    if(selected) filter.value = selected;
  }

  if(modal) modal.innerHTML = optsModal;
}

function normalizarEtapaDoc(etapa){
  const e = (etapa || "Concepción").toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  if(e.includes("plan")) return "planeamiento";
  if(e.includes("ejec")) return "ejecucion";
  if(e.includes("cier")) return "cierre";
  return "concepcion";
}

function documentoCard(d){
  return `
    <div class="doc-mini-card">
      <div class="doc-mini-head">
        <strong>${d.nombre || "-"}</strong>
        <span class="badge">${d.categoria || "General"}</span>
      </div>
      <div class="doc-mini-meta">
        <span>📌 ${d.numero_op || "-"}</span>
        <span>📅 ${d.fecha || "-"}</span>
        <span>👤 ${d.usuario || "-"}</span>
      </div>
      <p>${d.descripcion || "-"}</p>
      <div class="actions">
        <button class="btn btn-primary" onclick="window.open('${d.enlace_onedrive}','_blank')">Abrir</button>
        <button class="btn btn-danger" onclick="eliminarDocumento(${d.id})">Eliminar</button>
      </div>
    </div>
  `;
}

function renderDocumentos(){
  const filtro = document.getElementById("doc-filter-proyecto")?.value || "";
  const q = (document.getElementById("doc-search")?.value || "").toLowerCase();

  const data = documentos.filter(d => {
    const txt = `${d.numero_op||""} ${d.proyecto||""} ${d.etapa||""} ${d.categoria||""} ${d.nombre||""} ${d.usuario||""} ${d.descripcion||""}`.toLowerCase();
    return !q || txt.includes(q);
  });

  const kpi = document.getElementById("documentos-kpis");
  if(kpi){
    const concepcion = data.filter(d => normalizarEtapaDoc(d.etapa) === "concepcion").length;
    const planeamiento = data.filter(d => normalizarEtapaDoc(d.etapa) === "planeamiento").length;
    const ejecucion = data.filter(d => normalizarEtapaDoc(d.etapa) === "ejecucion").length;
    const cierre = data.filter(d => normalizarEtapaDoc(d.etapa) === "cierre").length;

    kpi.innerHTML = `
      <div class="card kpi"><span>Total documentos</span><strong>${data.length}</strong></div>
      <div class="card kpi"><span>Concepción</span><strong>${concepcion}</strong></div>
      <div class="card kpi"><span>Planeamiento</span><strong>${planeamiento}</strong></div>
      <div class="card kpi"><span>Ejecución</span><strong>${ejecucion}</strong></div>
      <div class="card kpi"><span>Cierre</span><strong>${cierre}</strong></div>
    `;
  }

  const c1 = document.getElementById("doc-concepcion");
  const cp = document.getElementById("doc-planeamiento");
  const c2 = document.getElementById("doc-ejecucion");
  const c3 = document.getElementById("doc-cierre");

  if(!filtro){
    const msg = `<div class="doc-empty">Selecciona una OP para visualizar su documentación.</div>`;
    if(c1) c1.innerHTML = msg;
    if(cp) cp.innerHTML = msg;
    if(c2) c2.innerHTML = msg;
    if(c3) c3.innerHTML = msg;
    return;
  }

  const concepcion = data.filter(d => normalizarEtapaDoc(d.etapa) === "concepcion");
  const planeamiento = data.filter(d => normalizarEtapaDoc(d.etapa) === "planeamiento");
  const ejecucion = data.filter(d => normalizarEtapaDoc(d.etapa) === "ejecucion");
  const cierre = data.filter(d => normalizarEtapaDoc(d.etapa) === "cierre");

  if(c1) c1.innerHTML = concepcion.map(documentoCard).join("") || `<div class="doc-empty">Sin documentos de Concepción.</div>`;
  if(cp) cp.innerHTML = planeamiento.map(documentoCard).join("") || `<div class="doc-empty">Sin documentos de Planeamiento.</div>`;
  if(c2) c2.innerHTML = ejecucion.map(documentoCard).join("") || `<div class="doc-empty">Sin documentos de Ejecución.</div>`;
  if(c3) c3.innerHTML = cierre.map(documentoCard).join("") || `<div class="doc-empty">Sin documentos de Cierre.</div>`;
}

async function guardarDocumento(){
  const data = {
    proyecto_id: document.getElementById("doc-proyecto").value,
    etapa: document.getElementById("doc-etapa").value,
    categoria: document.getElementById("doc-categoria").value,
    fecha: document.getElementById("doc-fecha").value,
    nombre: document.getElementById("doc-nombre").value,
    enlace_onedrive: document.getElementById("doc-link").value,
    usuario: document.getElementById("doc-usuario").value,
    descripcion: document.getElementById("doc-desc").value
  };

  await api("/api/documentos", {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify(data)
  });

  document.querySelectorAll("#modal-documento input,#modal-documento textarea").forEach(i=>i.value="");
  closeModal("modal-documento");

  const filter = document.getElementById("doc-filter-proyecto");
  if(filter && data.proyecto_id) filter.value = data.proyecto_id;

  await cargarDocumentos();
}

async function eliminarDocumento(id){
  if(!confirm("¿Eliminar documento asociado?")) return;
  await api(`/api/documentos/${id}`, {method:"DELETE"});
  await cargarDocumentos();
}


async function agregarFilaPresupuesto(){
  if (!presupuestoActual) {
    alert("Selecciona un presupuesto primero.");
    return;
  }

  let categoria = prompt("Ingrese la partida principal / categoría (ejemplo: 1. Servicio):", "General");
  if (categoria === null) return;
  categoria = categoria.trim() || "General";

  let item = prompt("Ingrese el item de la subpartida (ejemplo: 1.1, 1.2):", "");
  if (item === null) return;

  await api("/api/presupuesto_partidas", {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({
      presupuesto_id: presupuestoActual,
      item: item,
      categoria: categoria,
      descripcion: "",
      proveedor: "",
      oc: "",
      cantidad: 1,
      costo_estimado: 0,
      costo_real: 0
    })
  });

  await abrirPresupuesto(presupuestoActual);
  await cargarPresupuestos();
  await cargarProyectos();
}

async function guardarPartida(id, campo, valor){
  await api(`/api/presupuesto_partidas/${id}`, {
    method:"PUT",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({campo, valor})
  });

  // No recarga toda la tabla para no interrumpir la edición.
  await cargarPresupuestos();
  await cargarProyectos();
}

async function eliminarPartida(id){
  if(!confirm("¿Eliminar esta partida del presupuesto?")) return;

  await api(`/api/presupuesto_partidas/${id}`, {method:"DELETE"});

  await abrirPresupuesto(presupuestoActual);
  await cargarPresupuestos();
  await cargarProyectos();
}


async function agregarSubpartidaCategoria(categoria){
  if (!presupuestoActual) {
    alert("Selecciona un presupuesto primero.");
    return;
  }

  const item = prompt(`Ingrese el item para la nueva subpartida de "${categoria}" (ejemplo: 1.2, 4.4):`, "");
  if (item === null) return;

  await api("/api/presupuesto_partidas", {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({
      presupuesto_id: presupuestoActual,
      item: item,
      categoria: categoria,
      descripcion: "",
      proveedor: "",
      oc: "",
      cantidad: 1,
      costo_estimado: 0,
      costo_real: 0
    })
  });

  await abrirPresupuesto(presupuestoActual);
  await cargarPresupuestos();
  await cargarProyectos();
}

async function guardarPartidaYRecargar(id, campo, valor){
  await guardarPartida(id, campo, valor);
  await abrirPresupuesto(presupuestoActual);
}





async function editarProyecto(id){
  const p = await api(`/api/proyectos/${id}`);

  document.getElementById("ep-id").value = p.id;
  document.getElementById("ep-nombre").value = p.nombre || "";
  document.getElementById("ep-cliente").value = p.cliente || "";
  document.getElementById("ep-ruc").value = p.ruc || "";
  document.getElementById("ep-comercial").value = p.comercial || "";
  document.getElementById("ep-op").value = p.numero_op || "";
  document.getElementById("ep-tipo").value = p.tipo_cliente || "Privado";
  document.getElementById("ep-tipo-proyecto").value = p.tipo_proyecto || "Proyecto";
  document.getElementById("ep-moneda").value = p.moneda || "USD";
  document.getElementById("ep-estimado").value = p.costo_estimado || 0;
  document.getElementById("ep-precio").value = p.precio_sin_igv || 0;
  document.getElementById("ep-fecha").value = p.fecha_asignacion || "";
  document.getElementById("ep-contacto").value = p.contacto || "";
  document.getElementById("ep-desc").value = p.descripcion || "";

  openModal("modal-editar-proyecto");
}

async function guardarEdicionProyecto(){
  const id = document.getElementById("ep-id").value;

  const data = {
    nombre: document.getElementById("ep-nombre").value,
    cliente: document.getElementById("ep-cliente").value,
    ruc: document.getElementById("ep-ruc").value,
    comercial: document.getElementById("ep-comercial").value,
    numero_op: document.getElementById("ep-op").value,
    tipo_cliente: document.getElementById("ep-tipo").value,
    tipo_proyecto: document.getElementById("ep-tipo-proyecto").value,
    moneda: document.getElementById("ep-moneda").value,
    costo_estimado: document.getElementById("ep-estimado").value,
    precio_sin_igv: document.getElementById("ep-precio").value,
    fecha_asignacion: document.getElementById("ep-fecha").value,
    contacto: document.getElementById("ep-contacto").value,
    descripcion: document.getElementById("ep-desc").value
  };

  await api(`/api/proyectos/${id}`, {
    method:"PUT",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify(data)
  });

  closeModal("modal-editar-proyecto");
  await cargarProyectos();
  alert("Proyecto actualizado correctamente.");
}


function abrirModalDuplicarPresupuesto(){
  if (!presupuestoActual) {
    alert("Selecciona un presupuesto primero.");
    return;
  }

  const sel = document.getElementById("dup-pres-proyecto");
  if (sel) {
    sel.innerHTML = `<option value="">Seleccionar OP destino...</option>` +
      proyectos.map(p => `<option value="${p.id}">${p.numero_op || "OP"} - ${p.nombre}</option>`).join("");
  }

  const actual = presupuestos.find(p => Number(p.id) === Number(presupuestoActual));
  if (actual) {
    document.getElementById("dup-pres-proyecto").value = actual.proyecto_id;
    document.getElementById("dup-pres-nombre").value = `${actual.nombre || "Presupuesto"} - Copia`;
    document.getElementById("dup-pres-moneda").value = "";
  }

  openModal("modal-duplicar-presupuesto");
}

async function duplicarPresupuestoActual(){
  abrirModalDuplicarPresupuesto();
}

async function confirmarDuplicarPresupuesto(){
  if (!presupuestoActual) {
    alert("Selecciona un presupuesto primero.");
    return;
  }

  const proyectoId = document.getElementById("dup-pres-proyecto").value;
  const nombre = document.getElementById("dup-pres-nombre").value;
  const moneda = document.getElementById("dup-pres-moneda").value;

  if (!proyectoId) {
    alert("Selecciona la OP / Proyecto destino.");
    return;
  }

  const r = await api(`/api/presupuestos/${presupuestoActual}/duplicar`, {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({
      proyecto_id: proyectoId,
      nombre: nombre,
      moneda: moneda
    })
  });

  presupuestoActual = r.id;

  closeModal("modal-duplicar-presupuesto");

  alert(`Presupuesto duplicado correctamente. Partidas copiadas: ${r.partidas_copiadas}`);

  await cargarPresupuestos();
  await abrirPresupuesto(presupuestoActual);
  await cargarProyectos();
}


function fechaInput(fecha){
  if(!fecha) return "";
  const f = new Date(fecha);
  if(!isNaN(f.getTime())){
    const y = f.getFullYear();
    const m = String(f.getMonth()+1).padStart(2, "0");
    const d = String(f.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }
  const s = String(fecha);
  if(/^\d{4}-\d{2}-\d{2}/.test(s)) return s.substring(0,10);
  return "";
}

async function agregarActividadCronograma(){
  if(!cronogramaActual){
    alert("Selecciona un cronograma primero.");
    return;
  }

  const item = prompt("Ingrese el item de la actividad/subactividad (ejemplo: 2, 2.1, 2.2):", "");
  if(item === null) return;

  const actividad = prompt("Ingrese el nombre de la actividad:", "Nueva actividad");
  if(actividad === null) return;

  await api("/api/actividades", {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({
      cronograma_id: cronogramaActual,
      item: item,
      actividad: actividad,
      responsable: "",
      fecha_inicio: "",
      fecha_fin: "",
      avance: 0,
      dependencias: "",
      nivel: (item.match(/\./g) || []).length
    })
  });

  await abrirCronograma(cronogramaActual);
  await cargarCronogramas();
  await cargarProyectos();
}

async function guardarActividadCampo(id, campo, valor){
  await api(`/api/actividades/${id}`, {
    method:"PUT",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({campo, valor})
  });

  // Recargar para recalcular superiores y barras.
  await abrirCronograma(cronogramaActual);
  await cargarCronogramas();
  await cargarProyectos();
}

async function eliminarActividadCronograma(id){
  if(!confirm("¿Eliminar esta actividad del cronograma?")) return;

  await api(`/api/actividades/${id}`, {method:"DELETE"});

  await abrirCronograma(cronogramaActual);
  await cargarCronogramas();
  await cargarProyectos();
}
