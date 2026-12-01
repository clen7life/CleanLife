//ClenLife - Frontend con Vue 3. Consume la API RESTful (/api/...).
const { createApp, ref, reactive, computed, onMounted } = Vue;

const EMPRESA = "CleanLife";
const TELEFONO = "+507 68715326";
const CORREO = "Clean7Life@gmail.com";
const DIRECCION = "Ciudad de Panamá, Panamá";


async function api(metodo, url, cuerpo, token) {
  const opciones = { method: metodo, headers: {} };
  if (cuerpo) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo);
  }
  if (token) opciones.headers["Authorization"] = "Bearer " + token;
  const r = await fetch(url, opciones);
  const datos = r.status === 204 ? null : await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((datos && datos.error) || "Error " + r.status);
  return datos;
}

function leerToken() {
  try { return sessionStorage.getItem("token") || ""; } catch (e) { return ""; }
}
function guardarToken(t) {
  try { t ? sessionStorage.setItem("token", t) : sessionStorage.removeItem("token"); } catch (e) {}
}

const ESTADOS_PROF = ["Pendiente", "Aprobado", "Rechazado"];
const ESTADOS_SOL = ["Nueva", "Confirmada", "Asignada", "Completada", "Cancelada"];

function fecha(s) {
  const d = new Date(String(s).replace(" ", "T") + "Z");
  return isNaN(d) ? s : d.toLocaleString("es-PA");
}
function fechaHoy() {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
}
const TEXTO_ESTADO = {
  Nueva: "En revisión. Pronto te diremos si tu solicitud fue aprobada.",
  Confirmada: "¡Aprobada! Confirmamos tu servicio.",
  Asignada: "¡Aprobada! Ya asignamos a un profesional para tu servicio.",
  Completada: "Servicio completado. ¡Gracias por confiar en nosotros!",
  Cancelada: "No aprobada o cancelada. Escríbenos desde Contacto si tienes dudas.",
};
function leerConsulta() {
  try { return JSON.parse(localStorage.getItem("consulta") || "{}"); } catch (e) { return {}; }
}
function guardarConsulta(c) {
  try { localStorage.setItem("consulta", JSON.stringify(c)); } catch (e) {}
}
function numeroSolicitud(id) { return "SV-" + String(id).padStart(5, "0"); }

const app = createApp({
  setup() {
    const vista = ref("inicio");
    const links = [
      { v: "inicio", t: "Inicio" },
      { v: "productos", t: "Productos" },
      { v: "contacto", t: "Contacto" },
    ];
    const masLinks = [
      { v: "servicios", t: "Servicios" },
      { v: "consulta", t: "Mi solicitud" },
      { v: "trabaja", t: "Trabaja con nosotros" },
    ];
    const menuAbierto = ref(false);
    const enMas = computed(() => masLinks.some((l) => l.v === vista.value));
    const categorias = ref([]);
    const todos = ref([]);
    const cargando = ref(true);
    const errorCarga = ref("");
    const filtro = reactive({ cat: "", q: "" });

    const contacto = reactive({ nombre: "", correo: "", telefono: "", mensaje: "" });
    const avisoContacto = ref("");
    const errorContacto = ref("");

    const token = ref(leerToken());
    const clave = ref("");
    const errorAdmin = ref("");
    const mensajes = ref([]);
    const nuevo = reactive({ nombre: "", categoria: "Hogar", precio: "", imagen: "", descripcion: "" });
    const subiendo = ref(false);

    const servicios = ref([]);
    const tiposLugar = ref([]);
    const profesionales = ref([]);
    const hoy = fechaHoy();
    const solicitud = reactive({ nombre: "", correo: "", telefono: "", tipo: "Casa", servicio: "", zona: "", fecha: "", detalles: "", profesional_id: "" });
    const avisoSolicitud = ref("");
    const errorSolicitud = ref("");
    const consulta = reactive({ numero: "", correo: "", ...leerConsulta() });
    const resultadoConsulta = ref(null);
    const errorConsulta = ref("");
    const registro = reactive({ nombre: "", telefono: "", correo: "", zona: "", tipoLugar: "", servicio: "", servicios: [], experiencia: 0, descripcion: "", acepta: false });
    const avisoRegistro = ref("");
    const errorRegistro = ref("");
    const solicitudesAdmin = ref([]);
    const profesionalesAdmin = ref([]);
    const aprobados = computed(() => profesionalesAdmin.value.filter((p) => p.estado === "Aprobado"));
    const pendientesProf = computed(() => profesionalesAdmin.value.filter((p) => p.estado === "Pendiente").length);
    const nuevasSol = computed(() => solicitudesAdmin.value.filter((s) => s.estado === "Nueva").length);
    const novedades = computed(() => todos.value.slice(0, 6));
    const visibles = computed(() => {
      const q = filtro.q.trim().toLowerCase();
      return todos.value
        .filter((p) => (!filtro.cat || p.categoria === filtro.cat) &&
          (!q || (p.nombre + " " + p.descripcion).toLowerCase().includes(q)))
        .sort((a, b) => a.categoria.localeCompare(b.categoria) || a.nombre.localeCompare(b.nombre));
    });

    function subirImagen(ev) {
      const archivo = ev.target.files[0];
      if (!archivo) return;
      errorAdmin.value = "";
      if (archivo.size > 2000000) { errorAdmin.value = "La imagen supera 2 MB."; ev.target.value = ""; return; }
      const lector = new FileReader();
      lector.onload = async () => {
        subiendo.value = true;
        try {
          const base64 = String(lector.result).split(",")[1];
          const r = await api("POST", "/api/imagen", { datos: base64 }, token.value);
          nuevo.imagen = r.imagen;
        } catch (e) { manejarError(e); }
        subiendo.value = false;
      };
      lector.readAsDataURL(archivo);
    }

    async function cargarProductos() {
      try {
        todos.value = await api("GET", "/api/productos");
        errorCarga.value = "";
      } catch (e) {
        errorCarga.value = "No se pudo cargar el catálogo: " + e.message;
      } finally {
        cargando.value = false;
      }
    }

    async function cargarMensajes() {
      try { mensajes.value = await api("GET", "/api/mensajes", null, token.value); }
      catch (e) { manejarError(e); }
    }

    function manejarError(e) {
      if (e.message.startsWith("No autorizado")) salir();
      errorAdmin.value = e.message;
    }

    function ir(v) {
      if (v === "admin" && !token.value) {
        vista.value = "admin";
        menuAbierto.value = false;
        window.scrollTo(0, 0);
        return;
      }
      vista.value = v;
      menuAbierto.value = false;
      window.scrollTo(0, 0);
      if (v === "servicios") cargarProfesionales();
      if (v === "consulta" && consulta.numero && consulta.correo) consultarSolicitud();
      if (v === "admin" && token.value) { cargarMensajes(); cargarAdminServicios(); }
    }

    function cotizar(p) {
      contacto.mensaje = "Hola, me interesa cotizar: " + p.nombre;
      ir("contacto");
    }

    async function enviarContacto() {
      avisoContacto.value = ""; errorContacto.value = "";
      try {
        await api("POST", "/api/mensajes", { ...contacto });
        avisoContacto.value = "¡Gracias! Recibimos tu mensaje y te contactaremos pronto.";
        Object.assign(contacto, { nombre: "", correo: "", telefono: "", mensaje: "" });
      } catch (e) { errorContacto.value = e.message; }
    }

    async function entrar() {
      errorAdmin.value = "";
      try {
        const r = await api("POST", "/api/login", { clave: clave.value });
        token.value = r.token; guardarToken(r.token); clave.value = "";
        cargarMensajes(); cargarAdminServicios();
      } catch (e) { errorAdmin.value = e.message; }
    }

    function salir() { token.value = ""; guardarToken(""); mensajes.value = []; solicitudesAdmin.value = []; profesionalesAdmin.value = []; }

    async function agregar() {
      errorAdmin.value = "";
      try {
        await api("POST", "/api/productos", { ...nuevo, precio: Number(nuevo.precio) }, token.value);
        Object.assign(nuevo, { nombre: "", precio: "", imagen: "", descripcion: "" });
        await cargarProductos();
      } catch (e) { manejarError(e); }
    }

    async function eliminar(p) {
      if (!confirm("¿Eliminar " + p.nombre + "?")) return;
      try { await api("DELETE", "/api/productos/" + p.id, null, token.value); await cargarProductos(); }
      catch (e) { manejarError(e); }
    }

    async function borrarMensaje(m) {
      try { await api("DELETE", "/api/mensajes/" + m.id, null, token.value); await cargarMensajes(); }
      catch (e) { manejarError(e); }
    }

    async function cargarServicios() {
      try {
        const r = await api("GET", "/api/servicios");
        servicios.value = r.servicios;
        tiposLugar.value = r.tipos;
        if (!solicitud.servicio) solicitud.servicio = r.servicios[0];
      } catch (e) {}
    }
    async function cargarProfesionales() {
      try { profesionales.value = await api("GET", "/api/profesionales"); } catch (e) {}
    }
    function contratar(p) {
      solicitud.profesional_id = p.id;
      if (p.servicios.length && !p.servicios.includes(solicitud.servicio)) solicitud.servicio = p.servicios[0];
      avisoSolicitud.value = ""; errorSolicitud.value = "";
      setTimeout(() => { const f = document.getElementById("form-solicitud"); if (f) f.scrollIntoView({ behavior: "smooth" }); }, 50);
    }
    async function enviarSolicitud() {
      avisoSolicitud.value = ""; errorSolicitud.value = "";
      try {
        const r = await api("POST", "/api/solicitudes", { ...solicitud });
        avisoSolicitud.value = "¡Solicitud enviada! Tu número es " + r.numero + ". Guárdalo: con él puedes ver si fue aprobada en «Mi solicitud».";
        Object.assign(consulta, { numero: r.numero, correo: solicitud.correo }); guardarConsulta({ ...consulta });
        resultadoConsulta.value = null;
        Object.assign(solicitud, { zona: "", fecha: "", detalles: "", profesional_id: "" });
      } catch (e) { errorSolicitud.value = e.message; }
    }
    async function consultarSolicitud() {
      resultadoConsulta.value = null; errorConsulta.value = "";
      try {
        resultadoConsulta.value = await api("POST", "/api/solicitudes/consulta", { ...consulta });
        guardarConsulta({ numero: consulta.numero, correo: consulta.correo });
      } catch (e) { errorConsulta.value = e.message; }
    }
    async function enviarRegistro() {
      avisoRegistro.value = ""; errorRegistro.value = "";
      try {
        await api("POST", "/api/profesionales", { ...registro, experiencia: Number(registro.experiencia) });
        avisoRegistro.value = "¡Gracias por registrarte! Revisaremos tu solicitud y te contactaremos.";
        Object.assign(registro, { nombre: "", telefono: "", correo: "", zona: "", tipoLugar: "", servicio: "", servicios: [], experiencia: 0, descripcion: "", acepta: false });
      } catch (e) { errorRegistro.value = e.message; }
    }

    async function cargarAdminServicios() {
      try {
        solicitudesAdmin.value = await api("GET", "/api/solicitudes", null, token.value);
        profesionalesAdmin.value = await api("GET", "/api/admin/profesionales", null, token.value);
      } catch (e) { manejarError(e); }
    }
    async function actualizarSolicitud(s, cambios) {
      try { Object.assign(s, await api("PUT", "/api/solicitudes/" + s.id, cambios, token.value)); }
      catch (e) { manejarError(e); cargarAdminServicios(); }
    }
    async function actualizarProfesional(p, estado) {
      try {
        const r = await api("PUT", "/api/profesionales/" + p.id, { estado }, token.value);
        p.estado = r.estado;
        if (estado !== "Aprobado") cargarAdminServicios();
      } catch (e) { manejarError(e); cargarAdminServicios(); }
    }
    async function borrarSolicitud(s) {
      if (!confirm("¿Eliminar la solicitud " + numeroSolicitud(s.id) + "?")) return;
      try { await api("DELETE", "/api/solicitudes/" + s.id, null, token.value); await cargarAdminServicios(); }
      catch (e) { manejarError(e); }
    }
    async function borrarProfesional(p) {
      if (!confirm("¿Eliminar a " + p.nombre + "?")) return;
      try { await api("DELETE", "/api/profesionales/" + p.id, null, token.value); await cargarAdminServicios(); }
      catch (e) { manejarError(e); }
    }

    onMounted(async () => {
      document.addEventListener("click", (e) => { if (!e.target.closest(".mas")) menuAbierto.value = false; });

      // Atajo Ctrl + Shift + A para abrir la pantalla de acceso al admin
      window.addEventListener("keydown", (e) => {
        if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "a") {
          e.preventDefault();
          vista.value = "admin";
        }
      });

      try { categorias.value = await api("GET", "/api/categorias"); } catch (e) {}
      cargarServicios();
      cargarProductos();
    });

    return {
      EMPRESA, TELEFONO, CORREO, DIRECCION, anio: new Date().getFullYear(),
      vista, links, masLinks, menuAbierto, enMas, categorias, todos, cargando, errorCarga, filtro, novedades, visibles,
      contacto, avisoContacto, errorContacto, token, clave, errorAdmin, mensajes, nuevo,
      ir, cotizar, enviarContacto, entrar, salir, agregar, eliminar, borrarMensaje, subirImagen, subiendo,
      servicios, tiposLugar, profesionales, hoy, solicitud, avisoSolicitud, errorSolicitud,
      registro, avisoRegistro, errorRegistro, solicitudesAdmin, profesionalesAdmin,
      aprobados, pendientesProf, nuevasSol, ESTADOS_PROF, ESTADOS_SOL, fecha, numeroSolicitud,
      TEXTO_ESTADO, consulta, resultadoConsulta, errorConsulta, consultarSolicitud,
      contratar, enviarSolicitud, enviarRegistro, actualizarSolicitud, actualizarProfesional,
      borrarSolicitud, borrarProfesional,
    };
  },

  template: `
  <header class="top"><div class="wrap nav">
    <a class="logo" href="#" @click.prevent="ir('inicio')">{{ EMPRESA }}</a>
    <nav>
      <a v-for="l in links" :key="l.v" href="#" :class="{ activo: vista === l.v }" @click.prevent="ir(l.v)">{{ l.t }}</a>
      <div class="mas">
        <button type="button" class="mas-btn" :class="{ activo: enMas }" aria-label="Más opciones" :aria-expanded="menuAbierto" @click="menuAbierto = !menuAbierto">⋮</button>
        <div v-if="menuAbierto" class="mas-menu">
          <a v-for="l in masLinks" :key="l.v" href="#" :class="{ activo: vista === l.v }" @click.prevent="ir(l.v)">{{ l.t }}</a>
        </div>
      </div>
    </nav>
  </div></header>

  <main>
    <template v-if="vista === 'inicio'">
      <section class="hero"><div class="wrap">
        <h1>Todo para un espacio <span>limpio y seguro</span></h1>
        <p><h2>Atendemos hogares, departamentos, oficinas, empresas y almacenes con equipos capacitados, productos profesionales y horarios que se adaptan a su operación. También vendemos los mismos productos que usamos.</h2></p>
        <div class="acciones">
          <button class="btn" @click="ir('productos')">Ver catálogo</button>
          <button class="btn sec" @click="ir('contacto')">Pedir cotización</button>
        </div>
      </div></section>

      <section class="wrap seccion"><div class="beneficios">
        <div><b>Entrega rápida</b><span>En toda la ciudad</span></div>
        <div><b>Calidad garantizada</b><span>Fórmulas concentradas</span></div>
        <div><b>Atención directa</b><span>Te asesoramos sin costo</span></div>
        <div><b>{{ todos.length }} productos</b><span>Catálogo siempre actualizado</span></div>
      </div></section>

      <section class="wrap seccion"><h2>Categorías</h2>
        <div class="chips">
          <button v-for="c in categorias" :key="c" class="chip" @click="filtro.cat = c; ir('productos')">{{ c }}</button>
        </div>
      </section>

      <section class="wrap seccion"><h2>Novedades</h2>
        <p v-if="cargando">Cargando…</p>
        <p v-if="errorCarga" class="err">{{ errorCarga }}</p>
        <div class="grid"><tarjeta v-for="p in novedades" :key="p.id" :p="p" @cotizar="cotizar"/></div>
      </section>

      <section class="wrap seccion"><div class="servicios-cta">
        <div>
          <h2>Servicios de limpieza para tu casa o empresa</h2>
          <p>Personal de limpieza a domicilio. Elige un profesional aprobado por nuestro equipo y nosotros coordinamos el servicio.</p>
        </div>
        <div class="acciones">
          <button class="btn" @click="ir('servicios')">Contratar un servicio</button>
          <button class="btn sec oscuro" @click="ir('trabaja')">Quiero trabajar con ustedes</button>
        </div>
      </div></section>
    </template>

    <section v-else-if="vista === 'productos'" class="wrap seccion">
      <h1 class="t">Catálogo</h1>
      <div class="buscar"><input v-model="filtro.q" placeholder="Buscar producto…" maxlength="60"></div>
      <div class="chips">
        <button class="chip" :class="{ on: !filtro.cat }" @click="filtro.cat = ''">Todos</button>
        <button v-for="c in categorias" :key="c" class="chip" :class="{ on: filtro.cat === c }" @click="filtro.cat = c">{{ c }}</button>
      </div>
      <p v-if="errorCarga" class="err">{{ errorCarga }}</p>
      <div class="grid"><tarjeta v-for="p in visibles" :key="p.id" :p="p" @cotizar="cotizar"/></div>
      <p v-if="!cargando && !visibles.length">No encontramos productos con ese criterio.</p>
    </section>

    <section v-else-if="vista === 'servicios'" class="wrap seccion">
      <h1 class="t">Servicios de limpieza</h1>
      <p>Enviamos personal de limpieza a tu casa o local. Elige a un profesional o deja que nosotros asignemos uno, y te contactamos para confirmar.</p>
      <div class="etiquetas"><span class="etq" v-for="s in servicios" :key="s">{{ s }}</span></div>

      <h2>Nuestros profesionales</h2>
      <p v-if="!profesionales.length">Pronto verás aquí a los profesionales aprobados por nuestro equipo. Mientras tanto, puedes enviar tu solicitud y nosotros asignamos a alguien.</p>
      <div class="grid">
        <article v-for="p in profesionales" :key="p.id" class="card">
          <span class="tag">{{ p.experiencia }} {{ p.experiencia === 1 ? 'año' : 'años' }} de experiencia</span>
          <h3>{{ p.nombre }}</h3>
          <p>Zona: {{ p.zona }}<br>{{ p.servicios.join(', ') }}</p>
          <p v-if="p.descripcion">{{ p.descripcion }}</p>
          <button class="btn peq" @click="contratar(p)">Contratar</button>
        </article>
      </div>

      <div class="estrecho" id="form-solicitud">
        <h2>Solicita un servicio</h2>
        <div v-if="avisoSolicitud" class="ok">{{ avisoSolicitud }} <button type="button" class="link" @click="ir('consulta')">Ver estado ahora</button></div>
        <div v-if="errorSolicitud" class="err">{{ errorSolicitud }}</div>
        <form class="form" @submit.prevent="enviarSolicitud">
          <label>Profesional (opcional)
            <select v-model="solicitud.profesional_id">
              <option value="">Que la empresa asigne uno</option>
              <option v-for="p in profesionales" :key="p.id" :value="p.id">{{ p.nombre }} · {{ p.zona }}</option>
            </select>
          </label>
          <label>Nombre<input v-model="solicitud.nombre" required maxlength="100"></label>
          <label>Correo<input type="email" v-model="solicitud.correo" required maxlength="120"></label>
          <label>Teléfono<input v-model="solicitud.telefono" required minlength="6" maxlength="30"></label>
          <label>Tipo de lugar<select v-model="solicitud.tipo" required><option value="" disabled>-- Elegir --</option><option v-for="t in tiposLugar" :key="t">{{ t }}</option></select></label>
          <label>Servicio<select v-model="solicitud.servicio" required><option value="" disabled>-- Elegir --</option><option v-for="s in servicios" :key="s">{{ s }}</option></select></label>
          <label>Zona o dirección<input v-model="solicitud.zona" required minlength="2" maxlength="120" placeholder="Ej.: San Francisco, Ciudad de Panamá"></label>
          <label>Fecha deseada<input type="date" v-model="solicitud.fecha" :min="hoy" required></label>
          <label>Detalles (opcional)<textarea v-model="solicitud.detalles" rows="3" maxlength="1000" placeholder="Número de habitaciones, tamaño, horario preferido…"></textarea></label>
          <button class="btn">Solicitar servicio</button>
        </form>
      </div>
    </section>

    <section v-else-if="vista === 'consulta'" class="wrap seccion estrecho">
      <h1 class="t">Mi solicitud</h1>
      <p>Escribe el número que recibiste al solicitar el servicio y el correo que usaste. Aquí verás si tu solicitud fue aprobada.</p>
      <div v-if="errorConsulta" class="err">{{ errorConsulta }}</div>
      <form class="form" @submit.prevent="consultarSolicitud">
        <label>Número de solicitud<input v-model="consulta.numero" required maxlength="12" placeholder="SV-00001"></label>
        <label>Correo<input type="email" v-model="consulta.correo" required maxlength="120"></label>
        <button class="btn">Consultar</button>
      </form>
      <div v-if="resultadoConsulta" class="ok">
        <b>{{ resultadoConsulta.numero }}</b> · Estado: <b>{{ resultadoConsulta.estado }}</b><br>
        {{ TEXTO_ESTADO[resultadoConsulta.estado] }}<br>
        {{ resultadoConsulta.servicio }} · Fecha deseada: {{ resultadoConsulta.fecha }}
        <template v-if="resultadoConsulta.profesional"><br>Profesional: {{ resultadoConsulta.profesional }}</template>
      </div>
    </section>

    <section v-else-if="vista === 'trabaja'" class="wrap seccion estrecho">
      <h1 class="t">Trabaja con nosotros</h1>
      <p>Regístrate. Revisaremos tu solicitud y, si la aprobamos, aparecerás en nuestra página para que los clientes puedan contratarte.</p>

      <div v-if="avisoRegistro" class="ok">{{ avisoRegistro }}</div>
      <div v-if="errorRegistro" class="err">{{ errorRegistro }}</div>

      <form class="form" @submit.prevent="enviarRegistro">
        <label>Nombre completo
          <input v-model="registro.nombre" required maxlength="100">
        </label>

        <label>Teléfono
          <input v-model="registro.telefono" required minlength="6" maxlength="30">
        </label>

        <label>Correo
          <input type="email" v-model="registro.correo" required maxlength="120">
        </label>

        <label>Zona donde trabajas
          <input v-model="registro.zona" required minlength="2" maxlength="100" placeholder="Ej.: San Miguelito">
        </label>

        <label>Tipo de lugar donde trabajas
          <select v-model="registro.tipoLugar" required>
            <option value="" disabled>-- Elegir --</option>
            <option v-for="t in tiposLugar" :key="t" :value="t">{{ t }}</option>
          </select>
        </label>

        <label>Servicio principal que ofreces
          <select v-model="registro.servicio" required>
            <option value="" disabled>-- Elegir --</option>
            <option v-for="s in servicios" :key="s" :value="s">{{ s }}</option>
          </select>
        </label>

        <div class="grupo">
          <b>Servicios que ofreces</b>
          <label class="check" v-for="s in servicios" :key="s">
            <input type="checkbox" :value="s" v-model="registro.servicios"> {{ s }}
          </label>
        </div>

        <label>Años de experiencia
          <input type="number" v-model="registro.experiencia" min="0" max="60" required>
        </label>

        <label>Cuéntanos sobre ti (opcional)
          <textarea v-model="registro.descripcion" rows="3" maxlength="500"></textarea>
        </label>

        <label class="check">
          <input type="checkbox" v-model="registro.acepta" required>
          Acepto que la empresa guarde mis datos para contactarme, y que mi primer nombre, zona y servicios se muestren en la página. Mi teléfono y correo no se publican.
        </label>

        <button class="btn" type="submit">Enviar registro</button>
      </form>
    </section>

    <section v-else-if="vista === 'contacto'" class="wrap seccion estrecho">
      <h1 class="t">Contáctanos</h1>
      <p>Cuéntanos qué necesitas y te enviamos una cotización.</p>
      <div v-if="avisoContacto" class="ok">{{ avisoContacto }}</div>
      <div v-if="errorContacto" class="err">{{ errorContacto }}</div>
      <form class="form" @submit.prevent="enviarContacto">
        <label>Nombre<input v-model="contacto.nombre" required maxlength="100"></label>
        <label>Correo<input type="email" v-model="contacto.correo" required maxlength="120"></label>
        <label>Teléfono (opcional)<input v-model="contacto.telefono" maxlength="30"></label>
        <label>Mensaje<textarea v-model="contacto.mensaje" rows="5" required maxlength="2000"></textarea></label>
        <button class="btn">Enviar mensaje</button>
      </form>
    </section>

    <section v-else-if="vista === 'admin'" class="wrap seccion">
      <template v-if="!token">
        <div class="estrecho">
          <h1 class="t">Administración</h1>
          <div v-if="errorAdmin" class="err">{{ errorAdmin }}</div>
          <form class="form" @submit.prevent="entrar">
            <label>Contraseña<input type="password" v-model="clave" required autofocus></label>
            <button class="btn">Entrar</button>
          </form>
        </div>
      </template>
      <template v-else>
        <div class="barra"><h1 class="t">Panel de administración</h1><button class="link" @click="salir">Cerrar sesión</button></div>
        <div v-if="errorAdmin" class="err">{{ errorAdmin }}</div>

        <h2>Solicitudes de servicio ({{ solicitudesAdmin.length }}) <span v-if="nuevasSol" class="badge">{{ nuevasSol }} nuevas</span></h2>
        <p v-if="!solicitudesAdmin.length">Sin solicitudes todavía.</p>
        <div v-for="s in solicitudesAdmin" :key="s.id" class="reg">
          <div class="cab">
            <b>{{ numeroSolicitud(s.id) }}</b><small>{{ fecha(s.creado) }}</small>
            <select :value="s.estado" @change="actualizarSolicitud(s, { estado: $event.target.value })">
              <option v-for="e in ESTADOS_SOL" :key="e">{{ e }}</option>
            </select>
          </div>
          <p><b>{{ s.nombre }}</b> · {{ s.telefono }} · {{ s.correo }}</p>
          <p>{{ s.servicio }} · {{ s.tipo }} · {{ s.zona }} · Fecha deseada: {{ s.fecha }}</p>
          <p v-if="s.detalles"><i>{{ s.detalles }}</i></p>
          <p v-if="s.profesional && s.estado === 'Nueva'"><b>El cliente pidió a {{ s.profesional }}.</b> Confirma la solicitud.</p>
          <div class="cab">
            <label>Profesional:
              <select :value="s.profesional_id || ''" @change="actualizarSolicitud(s, { profesional_id: $event.target.value })">
                <option value="">Sin asignar</option>
                <option v-for="p in aprobados" :key="p.id" :value="p.id">{{ p.nombre }} ({{ p.zona }})</option>
              </select>
            </label>
            <button class="link" @click="borrarSolicitud(s)">Eliminar</button>
          </div>
          <label>Notas internas (solo las ve la empresa)
            <textarea v-model="s.notas" rows="2" maxlength="1000" placeholder="Ej.: llamé al cliente, pagó la mitad…"></textarea>
          </label>
          <button class="btn peq" @click="actualizarSolicitud(s, { notas: s.notas })">Guardar nota</button>
        </div>

        <h2>Profesionales registrados ({{ profesionalesAdmin.length }}) <span v-if="pendientesProf" class="badge">{{ pendientesProf }} por revisar</span></h2>
        <p v-if="!profesionalesAdmin.length">Nadie se ha registrado todavía.</p>
        <div v-for="p in profesionalesAdmin" :key="p.id" class="reg">
          <div class="cab">
            <b>{{ p.nombre }}</b><small>{{ fecha(p.creado) }}</small>
            <select :value="p.estado" @change="actualizarProfesional(p, $event.target.value)">
              <option v-for="e in ESTADOS_PROF" :key="e">{{ e }}</option>
            </select>
          </div>
          <p>{{ p.telefono }} · {{ p.correo }} · Zona: {{ p.zona }} · {{ p.experiencia }} años de experiencia</p>
          <p>{{ p.servicios.join(', ') }}</p>
          <p v-if="p.descripcion"><i>{{ p.descripcion }}</i></p>
          <button class="link" @click="borrarProfesional(p)">Eliminar</button>
        </div>

        <h2>Agregar

                <h2>Agregar producto</h2>
        <form class="form fila" @submit.prevent="agregar">
          <input v-model="nuevo.nombre" placeholder="Nombre" required>
          <select v-model="nuevo.categoria"><option v-for="c in categorias" :key="c">{{ c }}</option></select>
          <input v-model="nuevo.precio" type="number" step="0.01" min="0" placeholder="Precio" required>
          <label class="archivo">📷 Foto (JPG, PNG o WEBP, máx. 2 MB)
            <input type="file" accept="image/jpeg,image/png,image/webp" @change="subirImagen">
          </label>
          <img v-if="nuevo.imagen" :src="nuevo.imagen" class="vista" alt="Vista previa">
          <span v-if="subiendo">Subiendo…</span>
          <input v-model="nuevo.descripcion" placeholder="Descripción corta">
          <button class="btn peq" :disabled="subiendo">Guardar</button>
        </form>

        <h2>Productos ({{ todos.length }})</h2>
        <div class="tabla"><table>
          <tr><th>Producto</th><th>Categoría</th><th>Precio</th><th></th></tr>
          <tr v-for="p in todos" :key="p.id">
            <td><img v-if="p.imagen" :src="p.imagen" class="mini" alt=""> {{ p.nombre }}</td>
            <td>{{ p.categoria }}</td>
            <td>\${{ p.precio.toFixed(2) }}</td>
            <td><button class="link" @click="eliminar(p)">Eliminar</button></td>
          </tr>
        </table></div>

        <h2>Mensajes recibidos ({{ mensajes.length }})</h2>
        <p v-if="!mensajes.length">Sin mensajes todavía.</p>
        <div v-for="m in mensajes" :key="m.id" class="msg">
          <div><b>{{ m.nombre }}</b> · {{ m.correo }} · {{ m.telefono }} <small>{{ m.creado }}</small></div>
          <p>{{ m.mensaje }}</p>
          <button class="link" @click="borrarMensaje(m)">Borrar</button>
        </div>
      </template>
    </section>
  </main>

  <footer><div class="wrap foot">
    <div><strong>{{ EMPRESA }}</strong><br>Vida limpia.</div>
    <div>{{ DIRECCION }}<br>{{ TELEFONO }}<br>{{ CORREO }}</div>
    <div v-if="token"><a href="#" @click.prevent="ir('admin')">Administración</a></div>
  </div><p class="copy">© {{ anio }} {{ EMPRESA }}. Todos los derechos reservados.</p></footer>
  `,
});

app.component("tarjeta", {
  props: ["p"],
  emits: ["cotizar"],
  template: `
  <article class="card">
    <div class="foto" :class="{ vacia: !p.imagen }"><img v-if="p.imagen" :src="p.imagen" :alt="p.nombre" loading="lazy"></div>
    <span class="tag">{{ p.categoria }}</span>
    <h3>{{ p.nombre }}</h3>
    <p>{{ p.descripcion }}</p>
    <div class="precio">\${{ p.precio.toFixed(2) }}</div>
    <button class="btn peq" @click="$emit('cotizar', p)">Cotizar</button>
  </article>`,
});

app.mount("#app");
