#!/usr/bin/env python3
"""Aplica la imagen de PROETI Asistencia sobre un árbol limpio de RustDesk.

Uso:  python3 scripts/aplicar_branding.py <arbol> --version 1.4.9 --revision 1

Todo lo que toca está aquí, en un solo sitio, y cada cambio COMPRUEBA que el
texto original sigue existiendo exactamente como se esperaba. Si RustDesk
reorganiza su código en una versión nueva, el script se para con un mensaje
que dice qué fichero y qué cambio ya no encaja: nunca se publica un build
con el branding aplicado a medias.

Lo que NO se cambia, a propósito:
  - El nombre INTERNO (`APP_NAME` = "RustDesk"): decide las rutas de
    configuración (~/.config/rustdesk, /root/.config/rustdesk), el nombre del
    servicio y del paquete. En el equipo lo usan provision/40_services.sh,
    62_rustdesk_cm.sh, 80_cursor.sh, core/deviceid.php y el registro de
    seguridad. Solo cambia el nombre que se VE.
  - El servidor y su clave: no van en el repo (es público). Los pone
    `proeti/servidor.py` al compilar, a partir de los secrets de Actions.
"""
import argparse
import base64
import pathlib
import re
import shutil
import sys

import yaml

RAIZ = pathlib.Path(__file__).resolve().parent.parent

NOMBRE = "PROETI Asistencia"
NARANJA = "D05D27"   # botones (colores corporativos, CLAUDE.md §11)
NEGRO = "191718"     # cabeceras
NEGRO_2 = "3A3536"   # segundo tono del degradado de la tarjeta de conexión


class NoEncaja(Exception):
    pass


def sustituir(arbol, ruta, patron, nuevo, veces=1, que=""):
    """Sustituye `patron` (regex) por `nuevo` en `ruta`. Debe casar `veces` veces."""
    f = arbol / ruta
    texto = f.read_text(encoding="utf-8")
    encontrados = len(re.findall(patron, texto, flags=re.M))
    if encontrados != veces:
        raise NoEncaja(f"{ruta}: '{que}' casa {encontrados} veces (se esperaban {veces})")
    texto = re.sub(patron, nuevo, texto, flags=re.M)
    f.write_text(texto, encoding="utf-8", newline="\n")
    print(f"  ok  {ruta}: {que}")


def cambios_de_codigo(arbol):
    # 1. La tarjeta de la ventana de conexión (el recuadro que sale en la
    #    Odroid): degradado azul -> negro corporativo.
    sustituir(
        arbol, "flutter/lib/desktop/pages/server_page.dart",
        r"Color\(0xff00bfe1\),(\s*)Color\(0xff0071ff\),",
        rf"Color(0xff{NEGRO_2.lower()}),\1Color(0xff{NEGRO.lower()}),",
        que="degradado de la tarjeta de conexión",
    )
    # 2. Color de acento de toda la aplicación: azul -> naranja.
    common = "flutter/lib/common.dart"
    for nombre, alfa, original in [
        ("accent", "FF", "0071FF"),
        ("accent50", "77", "0071FF"),
        ("accent80", "AA", "0071FF"),
        ("button", "FF", "2C8CFF"),
        ("idColor", "FF", "00B6F0"),
    ]:
        sustituir(
            arbol, common,
            rf"(static const Color {nombre} = Color\(0x){alfa}{original}\);",
            rf"\g<1>{alfa}{NARANJA});",
            que=f"MyTheme.{nombre}",
        )
    # 3. Nombre visible (títulos de ventana, textos). NO toca APP_NAME.
    for fn, envoltura in [
        ("main_get_app_name() -> String", "{}"),
        ("main_get_app_name_sync() -> SyncReturn<String>", "SyncReturn({})"),
    ]:
        cuerpo = envoltura.format("get_app_name()")
        nuevo = envoltura.format(f'"{NOMBRE}".to_owned()')
        sustituir(
            arbol, "src/flutter_ffi.rs",
            rf"(pub fn {re.escape(fn)} \{{\s*){re.escape(cuerpo)}",
            rf"\g<1>{nuevo}",
            que=f"nombre visible en {fn.split('(')[0]}",
        )
    # 4. Sin aviso de "nueva versión de RustDesk": ofrecería instalar el
    #    paquete OFICIAL encima del nuestro. Las versiones las publicamos
    #    nosotros.
    sustituir(
        arbol, "src/common.rs",
        r"(pub fn check_software_update\(\) \{\s*)if is_custom_client\(\) \{",
        r"\g<1>// PROETI Asistencia: las actualizaciones las publica PROETI.\n    if true {",
        que="aviso de actualización desactivado",
    )
    # 5. Entrada de escritorio.
    sustituir(arbol, "res/rustdesk.desktop", r"^Name=RustDesk$", f"Name={NOMBRE}",
              que="Name del .desktop")
    sustituir(arbol, "res/rustdesk.desktop", r"^GenericName=Remote Desktop$",
              "GenericName=Asistencia remota", que="GenericName del .desktop")
    sustituir(arbol, "res/rustdesk.desktop", r"^Comment=Remote Desktop$",
              "Comment=Asistencia remota de PROETI", que="Comment del .desktop")


def sesion_en_la_cabecera(arbol):
    """La ventana de conexión no se enseña: la sesión la enseña la cabecera de la
    interfaz del equipo, y el chat un panel a la derecha (proeti_interfaz,
    core/asistencia.php).

    Son piezas que van juntas. Ocultar la ventana sin publicar quién está dentro
    dejaría al cliente sin saber que hay alguien en su máquina.
    """
    # 6. Ocultar la ventana. RustDesk ya sabe hacerlo (`hide_cm`, la parte de
    #    Flutter la respeta entera: main.dart y server_model.dart), pero solo lo
    #    permite a clientes de pago o con otro nombre interno, y el nuestro sigue
    #    siendo «RustDesk» a propósito. Además exige aceptar solo por contraseña
    #    permanente; aquí no hace falta: en el kiosko no hay nadie que pulse
    #    «Aceptar», así que una conexión sin contraseña se queda sin atender.
    #    `proeti-ver-recuadro = 'Y'` en [options] de RustDesk2.toml la vuelve a
    #    enseñar, por si algún día hiciera falta.
    sustituir(
        arbol, "src/ipc.rs",
        r'(\} else if name == "hide_cm" \{\n(\s*))'
        r"value = if crate::hbbs_http::sync::is_pro\(\) \|\| crate::common::is_custom_client\(\)\s*"
        r"\{\s*Some\(hbb_common::password_security::hide_cm\(\)\.to_string\(\)\)\s*"
        r"\} else \{\s*None\s*\};",
        r"\g<1>// PROETI Asistencia: la sesión se ve en la cabecera del equipo (solo en el\n"
        r"\g<2>// kiosko, Linux; en Windows la ventana sale como siempre: quien está delante\n"
        r"\g<2>// del PC tiene que ver que alguien ha entrado).\n"
        r'\g<2>value = Some((cfg!(target_os = "linux")' "\n"
        r'\g<2>    && Config::get_option("proeti-ver-recuadro") != "Y").to_string());',
        que="ventana de conexión oculta (hide_cm)",
    )
    # 7. Publicar quién está dentro. El módulo es nuestro (codigo/src/); aquí solo
    #    se declara y se llama cuando entra o sale una conexión.
    destino = arbol / "src" / "proeti_asistencia.rs"
    if destino.exists():
        raise NoEncaja("src/proeti_asistencia.rs ya existe en RustDesk")
    shutil.copyfile(RAIZ / "codigo" / "src" / "proeti_asistencia.rs", destino)
    print("  ok  src/proeti_asistencia.rs")
    sustituir(
        arbol, "src/lib.rs", r"^mod ui_cm_interface;$",
        "mod ui_cm_interface;\n// PROETI Asistencia: quién está conectado, para la cabecera del equipo.\n"
        "mod proeti_asistencia;",
        que="declarar el módulo proeti_asistencia",
    )
    for funcion, llamada in [("add_connection", "add_connection(&client)"),
                             ("remove_connection", "remove_connection(id, close)")]:
        sustituir(
            arbol, "src/ui_cm_interface.rs",
            rf"^([ \t]*)self\.ui_handler\.{re.escape(llamada)};$",
            r"\g<0>\n\1crate::proeti_asistencia::publicar(&CLIENTS.read().unwrap());",
            que=f"publicar las sesiones en {funcion}",
        )
    # 8. El chat también va a la interfaz: lo que escribe el técnico se apunta
    #    para el panel del equipo (lo que escribe el equipo lo manda el propio
    #    módulo, con send_chat).
    sustituir(
        arbol, "src/ui_cm_interface.rs",
        r"^([ \t]*)self\.cm\.new_message\(self\.conn_id, text\);$",
        r"\1crate::proeti_asistencia::chat_entrante(self.conn_id, &text);\n\g<0>",
        que="apuntar el chat que llega del técnico",
    )
    # 9. Con la ventana oculta, RustDesk la volvería a sacar al llegar un mensaje
    #    de chat (showCmWindow sin mirar hideCm) o una llamada de voz
    #    (windowOnTop). El chat lo lleva la interfaz; la llamada de voz se queda
    #    sin contestar, como una conexión sin contraseña.
    sustituir(
        arbol, "flutter/lib/models/chat_model.dart",
        r"(if \(text\.isEmpty\) return;\n)([ \t]*)(if \(desktopType == DesktopType\.cm\) \{\n\s*await showCmWindow\(\);)",
        r"\1\2// PROETI Asistencia: con la ventana oculta, el chat lo lleva la interfaz del equipo.\n"
        r"\2if (desktopType == DesktopType.cm && session.serverModel.hideCm) return;\n\2\3",
        que="el chat no vuelve a sacar la ventana oculta",
    )
    sustituir(
        arbol, "flutter/lib/models/server_model.dart",
        r"(// Has incoming phone call, let's set the window on top\.\n\s*Future\.delayed\(Duration\.zero, \(\) \{\n\s*)"
        r"windowOnTop\(null\);",
        r"\1if (!hideCm) windowOnTop(null);",
        que="la llamada de voz no vuelve a sacar la ventana oculta",
    )
    # 10. (r4) Tampoco al ARRANCAR: el gestor de conexión arranca SIN interfaz.
    #     Con la ventana oculta (6), el gestor con Flutter (`--cm`) la enseñaba
    #     igual durante su arranque, unos 5 s en el Odroid: el lanzador de Linux
    #     la saca con opacidad 0 y sin compositor (el openbox del kiosko no tiene)
    #     eso no esconde nada. La r3 probó a no enseñarla (gtk_widget_realize) y
    #     el gestor ni siquiera llegaba a arrancar: cada conexión dejaba otro
    #     `--cm` colgado y nadie publicaba la sesión. Ahora el servicio lanza
    #     `--cm-no-ui`, el modo que RustDesk ya tiene para equipos sin
    #     escritorio: la misma lógica de conexiones (ConnectionManager, donde
    #     publica proeti_asistencia), solo Rust, sin Flutter ni ventana, y
    #     bastante menos memoria. Con `proeti-ver-recuadro = 'Y'`, el de siempre.
    #
    #     (r5) RustDesk 1.5 QUITÓ el modo `--cm-no-ui`: ya no está en core_main,
    #     ni `start_cm_no_ui`, ni en `is_cm()`. Lo devolvemos nosotros, igual que
    #     estaba en la 1.4.9 (la r4 probada en máquina):
    #       a) core_main: `--cm-no-ui` arranca el gestor sin Flutter y no vuelve.
    #       b) flutter.rs: `start_cm_no_ui()`, el `start_ipc` de siempre, pero en
    #          el hilo principal (bloquea: es el proceso entero).
    #       c) common.rs: `is_cm()` también para `--cm-no-ui`. Sin esto, al
    #          reiniciar el servicio («Terminar asistencia») el gestor no se
    #          enteraría de que el servidor se ha ido (`quit_cm`) y se quedaría
    #          colgado, y el siguiente arrancaría otro.
    #     La limpieza explícita de `--cm-no-ui` que tenía linux.rs ya no hace
    #     falta: el gestor es hijo del servicio (mismo cgroup), systemd lo mata al
    #     reiniciarlo, y `get_cm()` lo ve igual (busca «<exe> --cm» en cmdline).
    sustituir(
        arbol, "src/core_main.rs",
        r'(\} else if args\[0\] == "--cm" \{\n(?:[ \t]*//[^\n]*\n)*[ \t]*crate::ui_interface::start_option_status_sync\(\);\n)'
        r'([ \t]*)(\} else if args\[0\] == "--whiteboard" \{)',
        r'\g<1>\g<2>} else if args[0] == "--cm-no-ui" {' "\n"
        r"\g<2>    // PROETI Asistencia: el gestor de conexión sin interfaz (RustDesk 1.5 lo quitó).\n"
        r'\g<2>    #[cfg(feature = "flutter")]' "\n"
        r'\g<2>    #[cfg(not(any(target_os = "android", target_os = "ios")))]' "\n"
        r"\g<2>    {\n"
        r"\g<2>        crate::ui_interface::start_option_status_sync();\n"
        r"\g<2>        crate::flutter::connection_manager::start_cm_no_ui();\n"
        r"\g<2>    }\n"
        r"\g<2>    return None;\n"
        r"\g<2>\g<3>",
        que="core_main: el modo --cm-no-ui",
    )
    sustituir(
        arbol, "src/flutter.rs",
        r"^([ \t]*)#\[inline\]\n[ \t]*pub fn cm_init\(\) \{$",
        r"\1// PROETI Asistencia: el gestor de conexión sin interfaz (RustDesk 1.5 lo quitó).\n"
        r'\1#[cfg(not(any(target_os = "android", target_os = "ios")))]' "\n"
        r"\1pub fn start_cm_no_ui() {\n"
        r"\1    use crate::ui_cm_interface::{start_ipc, ConnectionManager};\n"
        r'\1    #[cfg(target_os = "linux")]' "\n"
        r"\1    std::thread::spawn(crate::ipc::start_pa);\n"
        r"\1    start_ipc(ConnectionManager {\n"
        r"\1        ui_handler: FlutterHandler {},\n"
        r"\1    });\n"
        r"\1}\n\n"
        r"\g<0>",
        que="flutter.rs: start_cm_no_ui",
    )
    sustituir(
        arbol, "src/common.rs",
        r'(static ref IS_CM: bool = std::env::args\(\)\.nth\(1\) == Some\("--cm"\.to_owned\(\)\));',
        r'\1 || std::env::args().nth(1) == Some("--cm-no-ui".to_owned());',
        que="is_cm() también para --cm-no-ui",
    )
    sustituir(
        arbol, "src/server/connection.rs",
        r'^([ \t]*)let args = vec!\["--cm"\];$',
        r"\1// PROETI Asistencia: el gestor de conexión sin interfaz (la sesión y el chat\n"
        r"\1// los enseña la cabecera del equipo). Con proeti-ver-recuadro = 'Y', el de siempre.\n"
        r"\1// Solo en Linux: en Windows no hay kiosko y la ventana tiene que salir.\n"
        r'\1let args = if cfg!(target_os = "linux") && Config::get_option("proeti-ver-recuadro") != "Y" {' "\n"
        r'\1    vec!["--cm-no-ui"]' "\n"
        r"\1} else {" "\n"
        r'\1    vec!["--cm"]' "\n"
        r"\1};",
        que="el gestor de conexión arranca sin interfaz",
    )


def svg_con_png(png):
    datos = base64.b64encode(png.read_bytes()).decode()
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" width="512" height="512" '
        'viewBox="0 0 512 512">'
        f'<image width="512" height="512" xlink:href="data:image/png;base64,{datos}"/>'
        "</svg>\n"
    )


def imagenes(arbol):
    origen = RAIZ / "branding"
    # El icono del programa INSTALADO en Windows es el del runner de Flutter, no
    # res/icon.ico (ese es el del instalador portátil). En la r7 se cambió uno y no
    # el otro: el instalador salía con los cascos y el programa con el icono viejo.
    if (origen / "flutter/windows/runner/resources/app_icon.ico").read_bytes() != (origen / "res/icon.ico").read_bytes():
        raise NoEncaja("branding: app_icon.ico (programa instalado) y res/icon.ico (instalador) son distintos")
    for f in sorted(origen.rglob("*")):
        if f.is_file():
            destino = arbol / f.relative_to(origen)
            if not destino.parent.is_dir():
                raise NoEncaja(f"no existe la carpeta de destino {destino.parent.relative_to(arbol)}")
            shutil.copyfile(f, destino)
            print(f"  ok  {destino.relative_to(arbol)}")
    # Los SVG (icono del escritorio y reserva del icono de la app) llevan el
    # mismo PNG dentro: así no hay que mantener dos dibujos.
    svg = svg_con_png(origen / "res" / "icon.png")
    for ruta in ["res/scalable.svg", "flutter/assets/icon.svg"]:
        if not (arbol / ruta).is_file():
            raise NoEncaja(f"{ruta} ya no existe")
        (arbol / ruta).write_text(svg, encoding="utf-8", newline="\n")
        print(f"  ok  {ruta}")


# ── Workflow de compilación ─────────────────────────────────────────────────
# Se GENERA a partir del flutter-build.yml de la propia versión de RustDesk:
# así, cuando ellos cambian la receta (Flutter, vcpkg, dependencias), la
# nuestra cambia sola. Solo se queda con el job de Linux arm64.

def _repr_str(dumper, s):
    if "\n" in s:
        return dumper.represent_scalar("tag:yaml.org,2002:str", s, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", s)


yaml.SafeDumper.add_representer(str, _repr_str)


def _claves_on(x):
    """YAML 1.1 lee la clave `on:` como el booleano True. Pasa en la raíz del
    workflow y también DENTRO de la matriz de RustDesk (`on: ubuntu-22.04-arm`,
    que usa `runs-on: ${{ matrix.job.on }}`): si no se corrige en todas partes,
    el job se queda sin máquina y GitHub ni lo crea."""
    if isinstance(x, dict):
        return {("on" if k is True else k): _claves_on(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_claves_on(v) for v in x]
    return x


def _cargar(f):
    return _claves_on(yaml.safe_load(f.read_text(encoding="utf-8")))


def _volcar(wf, f, cabecera):
    texto = yaml.safe_dump(wf, sort_keys=False, width=10000, allow_unicode=True)
    f.write_text(cabecera + texto, encoding="utf-8", newline="\n")


def paso_servidor():
    return {
        "name": "Servidor de asistencia de PROETI",
        "env": {
            "PROETI_RENDEZVOUS_SERVER": "${{ secrets.PROETI_RENDEZVOUS_SERVER }}",
            "PROETI_RS_PUB_KEY": "${{ secrets.PROETI_RS_PUB_KEY }}",
        },
        "run": "python3 proeti/servidor.py libs/hbb_common/src/config.rs\n",
    }


# Pasos del job de Windows de RustDesk que no van con nosotros: la firma de
# código y las plantillas de cliente personalizado (piden SUS secrets; sin ellos
# ya se saltan, pero así no queda nada a medias), la metadata firmada de su
# autoactualizador, y la ventana TopMost del modo privacidad (sale de otro job
# suyo, que no compilamos). Y sus pruebas de Rust: con nuestro disparador
# (push de etiqueta) `!inputs.upload-artifact` sale verdadero y las correría,
# recompilando todo en perfil de test (+30 min); el job de Linux no las lleva.
_WIN_FUERA = ("sign", "template", "signed windows", "verify windows flutter version",
              "topmostwindow", "run the rust tests")


def job_windows(fb):
    """El job de Windows x64 de RustDesk: el .exe portable/instalable y el .msi.

    Para los PCs (técnicos de PROETI, o un cliente que quiera la asistencia en
    su ordenador). Lleva nuestro servidor y la imagen, pero NO lo del kiosko:
    la ventana de conexión sale como siempre (hide_cm y --cm-no-ui van con
    cfg!(target_os = "linux")). Sale SIN FIRMAR: Windows SmartScreen avisará
    al instalarlo hasta que PROETI tenga certificado de firma de código.
    """
    job = fb["jobs"].get("build-for-windows-flutter")
    if not job:
        raise NoEncaja("flutter-build.yml ya no tiene el job build-for-windows-flutter")
    matriz = [j for j in job["strategy"]["matrix"]["job"] if j.get("arch") == "x86_64"]
    if len(matriz) != 1:
        raise NoEncaja(f"build-for-windows-flutter: {len(matriz)} entradas x86_64 en la matriz (se esperaba 1)")
    job["strategy"]["matrix"]["job"] = matriz
    job["needs"] = ["generate-bridge"]

    pasos = [p for p in job["steps"]
             if not any(f in p.get("name", "").lower() for f in _WIN_FUERA)]
    nombres = [p.get("name") for p in pasos]
    for imprescindible in ["Checkout source code", "Build rustdesk",
                           "Build self-extracted executable", "Build msi", "Publish Release"]:
        if imprescindible not in nombres:
            raise NoEncaja(f"build-for-windows-flutter: no está el paso '{imprescindible}'")
    pasos.insert(nombres.index("Checkout source code") + 1, paso_servidor())
    # La imagen de Windows de GitHub dejó de traer `unzip` (visto el 2026-12-15;
    # el 11-11 aún lo traía). subosito/flutter-action descomprime Flutter con él
    # y, sin él, el paso sale VERDE sin Flutter: el fallo aparece después, como
    # «flutter: not recognized». Se instala antes, solo si falta.
    nombres = [p.get("name") for p in pasos]
    if "Install flutter" not in nombres:
        raise NoEncaja("build-for-windows-flutter: no está el paso 'Install flutter'")
    pasos.insert(nombres.index("Install flutter"), {
        "name": "unzip para flutter-action (la imagen de Windows ya no lo trae)",
        "shell": "pwsh",
        "run": "if (-not (Get-Command unzip -ErrorAction SilentlyContinue)) {\n"
               "  choco install unzip -y --no-progress\n"
               "}\n"
               "unzip -v | Select-Object -First 1\n",
    })
    job["steps"] = pasos
    return job


def workflows(arbol, version, revision):
    wfdir = arbol / ".github" / "workflows"
    fb = _cargar(wfdir / "flutter-build.yml")

    job = fb["jobs"].get("build-rustdesk-linux")
    if not job:
        raise NoEncaja("flutter-build.yml ya no tiene el job build-rustdesk-linux")
    matriz = [j for j in job["strategy"]["matrix"]["job"] if j.get("arch") == "aarch64"]
    if len(matriz) != 1:
        raise NoEncaja(f"build-rustdesk-linux: {len(matriz)} entradas aarch64 en la matriz (se esperaba 1)")
    job["strategy"]["matrix"]["job"] = matriz

    pasos = job["steps"]
    i = next((n for n, p in enumerate(pasos) if p.get("name") == "Checkout source code"), None)
    if i is None:
        raise NoEncaja("build-rustdesk-linux: no está el paso 'Checkout source code'")
    pasos.insert(i + 1, paso_servidor())
    # Arch Linux es solo x86_64: fuera.
    job["steps"] = [p for p in pasos if "archlinux" not in p.get("name", "").lower()]

    env = fb["env"]
    env["TAG_NAME"] = "${{ github.ref_name }}"
    env["UPLOAD_ARTIFACT"] = "true"
    # Su metadata firmada de autoactualización (1.5): aquí no se publica, y el
    # `inputs.*` del que sale no existe en un workflow lanzado por etiqueta.
    env["PUBLISH_UPDATE_METADATA"] = "false"

    # Desde la 1.5, generate-bridge espera a validate-update-metadata-keys (las
    # claves de SU autoactualizador firmado, que no usamos y no se copia): sin
    # quitarlo, GitHub rechaza el workflow entero y no llega a crear ningún job.
    bridge_job = fb["jobs"]["generate-bridge"]
    necesita = bridge_job.get("needs")
    if necesita is not None:
        necesita = [necesita] if isinstance(necesita, str) else necesita
        resto = [n for n in necesita if n != "validate-update-metadata-keys"]
        if resto:
            raise NoEncaja(f"generate-bridge espera a jobs que no se copian: {resto}")
        del bridge_job["needs"]

    compilar = {
        "name": f"{NOMBRE} — compilar (Linux arm64 + Windows x64)",
        "on": {"push": {"tags": ["proeti-*"]}, "workflow_dispatch": {}},
        "permissions": {"contents": "write"},
        "env": env,
        "jobs": {
            "generate-bridge": bridge_job,
            "build-rustdesk-linux": job,
            "build-for-windows-flutter": job_windows(fb),
        },
    }

    # El bridge: solo el de Flutter 3.24 (el de 3.44 es para Windows arm64).
    bridge = _cargar(wfdir / "bridge.yml")
    bm = bridge["jobs"]["generate_bridge"]["strategy"]["matrix"]["job"]
    bm = [j for j in bm if j.get("artifact-name") == "bridge-artifact"]
    if len(bm) != 1:
        raise NoEncaja("bridge.yml: no se encuentra la entrada 'bridge-artifact'")
    bridge["jobs"]["generate_bridge"]["strategy"]["matrix"]["job"] = bm

    # Fuera todos los demás workflows de RustDesk: en este repo no deben
    # dispararse (ni compilar Windows/Android/iOS, ni pedir sus secrets).
    for f in wfdir.iterdir():
        f.unlink()
    aviso = (f"# GENERADO por scripts/aplicar_branding.py a partir de RustDesk {version}\n"
             f"# (PROETI Asistencia r{revision}). No editar aquí: se rehace en cada versión.\n")
    _volcar(compilar, wfdir / "compilar.yml", aviso)
    _volcar(bridge, wfdir / "bridge.yml", aviso)
    print("  ok  .github/workflows/compilar.yml (+ bridge.yml; el resto, fuera)")


GRIS_CABECERA = "292522"  # cabecera del kiosko (proeti.css)
GRIS_SECCION = "F2F2F2"   # secciones alternas (CLAUDE.md §11)


def _en_bloque(arbol, ruta, inicio, fin, patron, nuevo, minimo, que):
    """Como `sustituir`, pero solo entre las líneas que empiezan en `inicio` y `fin`."""
    f = arbol / ruta
    texto = f.read_text(encoding="utf-8")
    a = texto.find(inicio)
    b = texto.find(fin, a + 1)
    if a < 0 or b < 0:
        raise NoEncaja(f"{ruta}: no encuentro el bloque '{inicio[:40]}'")
    bloque, n = re.subn(patron, nuevo, texto[a:b])
    if n < minimo:
        raise NoEncaja(f"{ruta}: '{que}' casa {n} veces (se esperaban al menos {minimo})")
    f.write_text(texto[:a] + bloque + texto[b:], encoding="utf-8", newline="\n")
    print(f"  ok  {ruta}: {que} ({n})")


def estetica_proeti(arbol):
    """La ventana con el aspecto del kiosko de las máquinas, SIN mover nada de sitio.

    Letra Roboto (la misma del kiosko), esquinas rectas, cabecera gris
    oscura con el filo naranja, avisos en negro con filo naranja en vez del
    degradado rosa, y fuera lo que lleva a la web de RustDesk. La disposición
    de la ventana es la de RustDesk tal cual.
    """
    common = "flutter/lib/common.dart"
    # 1. Roboto en los dos temas. Los .ttf van en branding/flutter/assets/
    #    (sacados de la Roboto del kiosko: assets/fonts/roboto-latin.woff2).
    sustituir(arbol, common,
              r"(useMaterial3: false,\n(\s*)brightness: Brightness\.(?:light|dark),)",
              r"\1\n\2fontFamily: 'Roboto',", veces=2, que="letra Roboto")
    sustituir(arbol, "flutter/pubspec.yaml",
              r"^(  fonts:\n)(    - family: GestureIcons)",
              "\\1    - family: Roboto\n      fonts:\n"
              "        - asset: assets/Roboto-Regular.ttf\n"
              "        - asset: assets/Roboto-Medium.ttf\n          weight: 500\n"
              "        - asset: assets/Roboto-Bold.ttf\n          weight: 700\n\\2",
              que="Roboto en el pubspec")
    # 2. Colores: gris de sección corporativo y naranja como color primario
    #    (foco de los campos, interruptores, selección), en vez del azul.
    sustituir(arbol, common, r"static const Color grayBg = Color\(0xFFEFEFF2\);",
              f"static const Color grayBg = Color(0xFF{GRIS_SECCION});", que="grayBg")
    sustituir(arbol, common, r"primary: Colors\.blue,", "primary: accent,",
              veces=2, que="color primario")
    sustituir(arbol, common, r"Color\(0xFF18191E\)", f"Color(0xFF{NEGRO})",
              veces=2, que="fondo del tema oscuro")
    sustituir(arbol, common, r"return Color\(0xFF2C8CFF\);", "return MyTheme.accent;",
              que="color de los avisos")
    # 3. Esquinas rectas en TODO (tarjetas, botones, campos, menús, diálogos,
    #    barra de la sesión remota). Los círculos de verdad (puntos de estado,
    #    avatares: BoxShape.circle, CircleBorder) no pasan por aquí y se quedan.
    #    La interfaz de móvil no se toca: no se compila para Windows ni Linux.
    lib = arbol / "flutter/lib"
    total = 0
    for f in sorted(lib.rglob("*.dart")):
        if "mobile" in f.relative_to(lib).parts:
            continue
        texto = f.read_text(encoding="utf-8")
        nuevo, n = re.subn(r"\b(Border)?Radius\.circular\([^()]*\)", r"\1Radius.zero", texto)
        nuevo, m = re.subn(r"\bStadiumBorder\(\)", "RoundedRectangleBorder()", nuevo)
        if n + m:
            f.write_text(nuevo, encoding="utf-8", newline="\n")
            total += n + m
    if total < 80:
        raise NoEncaja(f"esquinas rectas: solo {total} (se esperaban al menos 80)")
    print(f"  ok  flutter/lib: esquinas rectas ({total})")
    # La ventana misma (su marco redondeado cuando no está maximizada).
    sustituir(arbol, common, r": kFrame(?:ClipRRect)?BorderRadius,", ": 0,",
              veces=2, que="ventana con esquinas rectas")
    # Las tarjetas que no traen forma propia (Card sale con 4 px por defecto).
    sustituir(arbol, common, r"\n(\s*)dialogTheme: DialogTheme\(",
              r"\n\1cardTheme: const CardTheme(shape: RoundedRectangleBorder()),"
              r"\n\1dialogTheme: DialogTheme(", veces=2, que="tarjetas rectas")
    # 4. La cabecera: gris oscuro con el filo naranja de 3 px, en todas las ventanas.
    tab = "flutter/lib/desktop/widgets/tabbar_widget.dart"
    sustituir(arbol, tab, r"child: _buildBar\(\),",
              f"child: Container(decoration: BoxDecoration(color: Color(0xFF{GRIS_CABECERA}), "
              "border: Border(bottom: BorderSide(color: MyTheme.accent, width: 3))), "
              "child: _buildBar()),", que="cabecera gris con filo naranja")
    claro = ("TabbarTheme(\n"
             "      selectedTabIconColor: MyTheme.accent,\n"
             "      unSelectedTabIconColor: Color(0xFFBDBDBD),\n"
             "      selectedTextColor: Colors.white,\n"
             "      unSelectedTextColor: Color(0xFFBDBDBD),\n"
             "      selectedIconColor: Colors.white,\n"
             "      unSelectedIconColor: Color(0xFFD6D6D6),\n"
             f"      dividerColor: Color(0xFF{NEGRO_2}),\n"
             "      hoverColor: Colors.white12,\n"
             "      closeHoverColor: Colors.white24,\n"
             "      selectedTabBackgroundColor: Colors.white12);")
    sustituir(arbol, tab, r"static const light = TabbarTheme\([^;]*\);",
              "static const light = " + claro, que="colores de la cabecera (tema claro)")
    sustituir(arbol, tab, r"static const dark = TabbarTheme\([^;]*\);",
              "static const dark = " + claro, que="colores de la cabecera (tema oscuro)")
    sustituir(arbol, tab, r'const Text\(\s*"RustDesk",\s*style: TextStyle\(fontSize: 13\),\s*\)',
              f'Text("{NOMBRE}", style: TextStyle(fontSize: 13, color: Colors.white))',
              que="título de la cabecera")
    # 5. La ventana principal: los avisos en negro con filo naranja, y la barra
    #    naranja del ID y la contraseña a 3 px (el filo del kiosko).
    home = "flutter/lib/desktop/pages/desktop_home_page.dart"
    sustituir(arbol, home,
              r"decoration: BoxDecoration\(\s*gradient: LinearGradient\(\s*begin: Alignment\.centerLeft,"
              r"\s*end: Alignment\.centerRight,\s*colors: \[\s*Color\.fromARGB\(255, 226, 66, 188\),"
              r"\s*Color\.fromARGB\(255, 244, 114, 124\),\s*\],\s*\)\),",
              f"decoration: BoxDecoration(color: Color(0xFF{GRIS_CABECERA}), "
              "border: Border(left: BorderSide(color: MyTheme.accent, width: 4))),",
              que="avisos en gris oscuro con filo naranja")
    sustituir(arbol, home, r"(textSize: 20,\s*)radius: 10,", r"\1radius: 0,",
              que="botón de los avisos")
    sustituir(arbol, home,
              r"width: 2,(\s*(?:height: 52,\s*)?)decoration: (const )?BoxDecoration\(color: MyTheme\.accent\)",
              r"width: 3,\1decoration: \2BoxDecoration(color: MyTheme.accent)",
              veces=2, que="barra naranja del ID y la contraseña")
    # 5b. Ventana OSCURA por defecto (se puede cambiar en Ajustes), con los
    #     grises cálidos del kiosko en vez de los azulados de RustDesk.
    sustituir(arbol, common,
              r"(case \"dark\":\s*return ThemeMode\.dark;\s*)default:\s*return ThemeMode\.system;",
              r'\1case "system":\n        return ThemeMode.system;\n      default:\n        return ThemeMode.dark;',
              que="tema oscuro por defecto")
    sustituir(arbol, common, r"Color\(0xFF24252B\)", f"Color(0xFF{GRIS_CABECERA})",
              veces=5, que="grises del kiosko en el tema oscuro")
    sustituir(arbol, common, r"Color\.fromARGB\(255, 45, 46, 53\)", f"Color(0xFF{NEGRO_2})",
              que="color al pasar el ratón")
    # 5c. El panel izquierdo como el menú del kiosko: negro con filo naranja,
    #     el ID y la contraseña grandes (es lo que se dicta por teléfono).
    sustituir(arbol, home,
              r"width: isIncomingOnly \? 280\.0 : 200\.0,\s*color: Theme\.of\(context\)\.colorScheme\.background,",
              f"width: isIncomingOnly ? 280.0 : 320.0,\n        decoration: BoxDecoration(color: Color(0xFF{NEGRO}), "
              "border: Border(right: BorderSide(color: MyTheme.accent, width: 3))),",
              que="panel izquierdo negro con filo naranja")
    sustituir(arbol, home,
              r'(translate\("Your Desktop"\),\s*style: Theme\.of\(context\)\.textTheme\.titleLarge),',
              r"\1?.copyWith(fontWeight: FontWeight.bold),", que="«Tu escritorio» en negrita")
    sustituir(arbol, home, r"style: TextStyle\(\s*fontSize: 22,\s*\),",
              "style: TextStyle(fontSize: 24, fontWeight: FontWeight.w500),", que="ID más grande")
    sustituir(arbol, home, r"style: TextStyle\(fontSize: 15\),",
              "style: TextStyle(fontSize: 18, fontWeight: FontWeight.w500),",
              que="contraseña más grande")
    sustituir(arbol, home,
              r"CircleAvatar\(\s*radius: 15,\s*backgroundColor: hover\.value\s*\?[^:]*:\s*Theme\.of\(context\)\.colorScheme\.background,",
              "Container(\n            width: 30,\n            height: 30,\n"
              "            color: hover.value ? Colors.white12 : Colors.transparent,",
              que="botón de ajustes cuadrado")
    sustituir(arbol, home, r": Color\(0xFFDDDDDD\),", ": Colors.white54,", veces=2,
              que="iconos de la contraseña")
    # 5d. Las tarjetas de los equipos: color, icono y etiqueta según lo que hay al
    #     otro lado (iconos del menú del kiosko, versión oscura), y el NOMBRE
    #     PROPIO que le pone el técnico en grande, con el ID debajo. De momento el
    #     tipo sale de ese nombre (es como los nombra PROETI: «Avita HR Cuenca»,
    #     «Inv Payaruelo EM», «Flexión 1 HR Proeti»). Cuando la máquina mande su
    #     tipo (pendiente), eso irá delante.
    sustituir(arbol, common, r"\nWidget getPlatformImage\(String platform, \{double size = 50\}\) \{",
              r"""
// PROETI: qué equipo hay al otro lado (ver aplicar_branding.py, paso 5d).
String proetiTipo(String platform, String alias, String hostname) {
  if (platform == kPeerPlatformWindows || platform == kPeerPlatformMacOS) {
    return 'pc';
  }
  if (platform != kPeerPlatformLinux) return '';
  final nombre = (alias.isNotEmpty ? alias : hostname).toUpperCase();
  final palabras = nombre.split(RegExp(r'[^A-Z0-9]+'));
  bool empieza(String p) => palabras.any((w) => w.startsWith(p));
  bool es(String p) => palabras.contains(p);
  if (empieza('FLEX')) return 'flexion';
  if (empieza('HR')) return 'hidraulica';
  if (es('EM') || es('ME') || empieza('ELECTRO') || es('CBR') || empieza('MARSHALL')) {
    return 'electromecanica';
  }
  return 'maquina';
}

Widget proetiIcono(String platform, String alias, String hostname,
    {double size = 50}) {
  final t = proetiTipo(platform, alias, hostname);
  if (t.isEmpty) return getPlatformImage(platform, size: size);
  final icono =
      SvgPicture.asset('assets/proeti_$t.svg', height: size, width: size);
  if (t != 'pc') return icono;
  // El PC lleva en la esquina el símbolo de su sistema (el de RustDesk).
  return SizedBox(
      width: size,
      height: size,
      child: Stack(children: [
        icono,
        Positioned(
            right: 0,
            bottom: 0,
            child: getPlatformImage(platform, size: size * 0.38)),
      ]));
}

Color proetiFondo(String platform, String alias, String hostname, String id) {
  const fondos = {
    'hidraulica': 0xFF2A6496,
    'electromecanica': 0xFFB84A18,
    'flexion': 0xFF2E7D6B,
    'maquina': 0xFF5E5755,
    'pc': 0xFF455A64,
  };
  final c = fondos[proetiTipo(platform, alias, hostname)];
  return c != null ? Color(c) : str2color('$id$platform', 0x7f);
}

Widget proetiEtiqueta(String platform, String alias, String hostname) {
  const textos = {
    'hidraulica': 'HIDRÁULICA',
    'electromecanica': 'ELECTROMECÁNICA',
    'flexion': 'MARCO DE FLEXIÓN',
    'maquina': 'MÁQUINA PROETI',
    'pc': 'PC DE CLIENTE',
  };
  return Align(
      alignment: Alignment.centerLeft,
      child: Text(textos[proetiTipo(platform, alias, hostname)] ?? '',
          style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.bold,
              letterSpacing: 1,
              color: Colors.white)));
}

Widget getPlatformImage(String platform, {double size = 50}) {""",
              que="tipo de equipo, color, icono y etiqueta")
    pc = "flutter/lib/common/widgets/peer_card.dart"
    datos = "peer.platform, peer.alias, peer.hostname"
    sustituir(arbol, pc, r"getPlatformImage\(peer\.platform, size: isPortrait \? 38 : 30\)",
              f"proetiIcono({datos}, size: isPortrait ? 38 : 30)", que="icono en la lista")
    sustituir(arbol, pc, r"color: str2color\('\$\{peer\.id\}\$\{peer\.platform\}', 0x7f\),",
              f"color: proetiFondo({datos}, peer.id),", veces=2, que="color de cada tipo")
    sustituir(arbol, pc,
              r"Container\(\s*padding: const EdgeInsets\.all\(6\),\s*child:\s*getPlatformImage\(peer\.platform, size: 60\),\s*\),",
              f"proetiEtiqueta({datos}),\n                              Container(\n"
              "                                padding: const EdgeInsets.all(4),\n"
              f"                                child: proetiIcono({datos}, size: 52 * proetiEscala()),\n"
              "                              ),", que="etiqueta e icono de la tarjeta")
    sustituir(arbol, pc,
              r"Expanded\(\s*child: Text\(\s*peer\.alias\.isEmpty \? formatID\(peer\.id\) : peer\.alias,\s*"
              r"overflow: TextOverflow\.ellipsis,\s*style: Theme\.of\(context\)\.textTheme\.titleSmall,\s*\)\),\s*"
              r"\]\)\.paddingSymmetric\(vertical: 8\)\),",
              "Expanded(\n                            child: Column(\n"
              "                          crossAxisAlignment: CrossAxisAlignment.start,\n"
              "                          mainAxisSize: MainAxisSize.min,\n"
              "                          children: [\n"
              "                            Text(peer.alias.isEmpty ? 'Sin nombre' : peer.alias,\n"
              "                                maxLines: 1,\n"
              "                                overflow: TextOverflow.ellipsis,\n"
              "                                style: TextStyle(fontSize: 15 + 2.0 * proetiTamano.value, fontWeight: FontWeight.w500, "
              "color: peer.alias.isEmpty ? Colors.white54 : Colors.white)),\n"
              "                              Text('ID ${formatID(peer.id)}',\n"
              "                                  maxLines: 1,\n"
              "                                  overflow: TextOverflow.ellipsis,\n"
              "                                  style: TextStyle(fontSize: 12 + proetiTamano.value.toDouble(), color: Colors.white70)),\n"
              "                          ],\n"
              "                        )),\n"
              "                      ]).paddingSymmetric(vertical: 6)),",
              que="nombre propio en grande y el ID debajo")
    sustituir(arbol, pc, r"top: 4,\s*left: 12,\s*child: Icon\(Icons\.key, size: 12",
              "top: 6,\n            right: 30,\n            child: Icon(Icons.key, size: 12",
              que="la llave, fuera de la etiqueta")
    # 5e. Tamaño de las tarjetas: pequeña, mediana (por defecto) o grande, con un
    #     botón junto a «Cambiar vista». Caben por fila las que quepan en el ancho.
    sustituir(arbol, pc, r"(final peerCardUiType = PeerUiType\.grid\.obs;\n)",
              r"""\1
// PROETI: tamaño de las tarjetas (0 pequeña, 1 mediana, 2 grande).
final proetiTamano = (int.tryParse(
            bind.getLocalFlutterOption(k: 'proeti-tamano-tarjeta')) ??
        1)
    .clamp(0, 2)
    .toInt()
    .obs;
double proetiAnchoTarjeta() => const [220.0, 270.0, 330.0][proetiTamano.value];
double proetiAltoTarjeta() => const [156.0, 186.0, 222.0][proetiTamano.value];
double proetiEscala() => const [1.0, 1.2, 1.45][proetiTamano.value];
Future<void> proetiCambiaTamano() async {
  proetiTamano.value = (proetiTamano.value + 1) % 3;
  await bind.setLocalFlutterOption(
      k: 'proeti-tamano-tarjeta', v: '${proetiTamano.value}');
}
""", que="tamaño de las tarjetas")
    sustituir(arbol, "flutter/lib/common/widgets/peers_view.dart",
              r"width: 220, height: 140, child: visibilityChild",
              "width: proetiAnchoTarjeta(), height: proetiAltoTarjeta(), child: visibilityChild",
              que="tarjeta del tamaño elegido")
    sustituir(arbol, "flutter/lib/common/widgets/peer_tab_page.dart",
              r"\n(\s*)_createPeerViewTypeSwitch\(context\),",
              r"""
\1_hoverAction(
\1    context: context,
\1    toolTip: 'Tamaño de las tarjetas',
\1    onTap: () => proetiCambiaTamano(),
\1    child: Obx(() => Icon(
\1        const [
\1          Icons.photo_size_select_small,
\1          Icons.photo_size_select_large,
\1          Icons.photo_size_select_actual
\1        ][proetiTamano.value],
\1        size: 18))),
\1_createPeerViewTypeSwitch(context),""", que="botón del tamaño de las tarjetas")
    # 5f. «Conectar a otro equipo» pasa al panel izquierdo (más ancho, 320 px) y la
    #     derecha queda entera para las tarjetas. Es la MISMA ConnectionPage dos
    #     veces: una solo con la casilla del ID y otra solo con las tarjetas.
    con = "flutter/lib/desktop/pages/connection_page.dart"
    sustituir(arbol, con, r"const ConnectionPage\(\{Key\? key\}\) : super\(key: key\);",
              "const ConnectionPage(\n      {Key? key, this.proetiSoloCampo = false, this.proetiSinCampo = false})\n"
              "      : super(key: key);\n  final bool proetiSoloCampo;\n  final bool proetiSinCampo;",
              que="página de conexión partida en dos")
    sustituir(arbol, con,
              r"(Widget build\(BuildContext context\) \{\n\s*final isOutgoingOnly = bind\.isOutgoingOnly\(\);\n)",
              r"\1    if (widget.proetiSoloCampo) {\n"
              r"      return _buildRemoteIDTextField(context).marginOnly(left: 12, right: 12, top: 8);\n"
              r"    }\n", que="solo la casilla de conectar")
    sustituir(arbol, con,
              r"Row\(\s*children: \[\s*Flexible\(child: _buildRemoteIDTextField\(context\)\),\s*\],\s*\)\.marginOnly\(top: 22\),\s*"
              r"SizedBox\(height: 12\),\s*Divider\(\)\.paddingOnly\(right: 12\),",
              "if (!widget.proetiSinCampo) ...[\n              Row(\n                children: [\n"
              "                  Flexible(child: _buildRemoteIDTextField(context)),\n                ],\n"
              "              ).marginOnly(top: 22),\n              SizedBox(height: 12),\n"
              "              Divider().paddingOnly(right: 12),\n            ],\n"
              "            if (widget.proetiSinCampo) SizedBox(height: 16),",
              que="a la derecha, solo las tarjetas")
    sustituir(arbol, con, r"width: 320 \+ 20 \* 2,",
              "width: widget.proetiSoloCampo ? null : 320 + 20 * 2,", que="casilla al ancho del panel")
    sustituir(arbol, home, r"(if \(!isOutgoingOnly\) buildPasswordBoard\(context\),\n)",
              r"\1      if (!isIncomingOnly) ConnectionPage(proetiSoloCampo: true),\n",
              que="conectar, en el panel izquierdo")
    sustituir(arbol, home, r"child: ConnectionPage\(\),",
              "child: ConnectionPage(proetiSinCampo: true),", que="derecha sin la casilla")
    # 6. Nada que lleve a RustDesk: el aviso de «versión nueva» (las versiones
    #    de PROETI Asistencia salen de nuestro repositorio) y los enlaces de
    #    «Acerca de». El copyright de RustDesk SE QUEDA: lo exige su AGPL-3.0,
    #    igual que decir dónde está nuestro código.
    sustituir(arbol, home, r"if \(!bind\.isCustomClient\(\) &&\n(\s*)updateUrl\.isNotEmpty &&",
              r"if (false &&\n\1updateUrl.isNotEmpty &&", que="sin aviso de versión de RustDesk")
    ajustes = "flutter/lib/desktop/pages/desktop_setting_page.dart"
    sustituir(arbol, ajustes, r"title: translate\('About RustDesk'\)",
              "title: translate('About RustDesk').replaceAll('RustDesk', bind.mainGetAppNameSync())",
              que="título de Acerca de")
    sustituir(arbol, ajustes,
              r"InkWell\(\s*onTap: \(\) \{\s*launchUrlString\('https://rustdesk\.com/privacy\.html'\);"
              r"\s*\},\s*child: Text\(\s*translate\('Privacy Statement'\),\s*style: linkStyle,"
              r"\s*\)\.marginSymmetric\(vertical: 4\.0\)\),\s*",
              "", que="sin la política de privacidad de RustDesk")
    sustituir(arbol, ajustes, r"launchUrlString\('https://rustdesk\.com'\);",
              "launchUrlString('https://proetisa.com');", que="web de PROETI")
    sustituir(arbol, ajustes, r"decoration: const BoxDecoration\(color: Color\(0xFF2c8cff\)\),",
              f"decoration: const BoxDecoration(color: Color(0xFF{NEGRO}), "
              "border: Border(left: BorderSide(color: MyTheme.accent, width: 4))),",
              que="recuadro del copyright en negro")
    sustituir(arbol, ajustes,
              r"('Copyright © \$\{DateTime\.now\(\)\.toString\(\)\.substring\(0, 4\)\} Purslane Tech Pte\. Ltd\.\\n\$license')",
              f"'{NOMBRE} · PROETI, S.A.\\\\nBasado en RustDesk (AGPL-3.0). Código fuente: "
              "https://github.com/Proeti-S-A/rustdesk_proeti\\\\n\\\\n' + \\1",
              que="quién hace PROETI Asistencia y dónde está su código")


def msi_sustituye_exe(arbol):
    """r10: el .msi sustituye él mismo una instalación hecha con el .exe.

    RustDesk se niega a instalar el .msi si encuentra una instalación hecha con
    el .exe, y además el aviso (UI_AnotherAppDialog) viene sin botones, así que
    Windows Installer da el error 2866 y un 1603 sin explicar nada. Aquí el .msi
    la quita: después de que él mismo pare y borre el servicio y cierre los
    procesos, y antes de copiar, borra la clave de desinstalación de la versión
    .exe, sus accesos directos y la carpeta (solo si dentro hay RustDesk.exe).
    No se llama al desinstalador de la versión .exe: se cierra a sí mismo y deja
    un guion borrando la carpeta en segundo plano, a la vez que el .msi copia.
    La configuración del usuario (ID, equipos, servidor) no se toca."""
    wxs = "res/msi/Package/Package.wxs"
    cond = 'NOT Installed AND (APP_WINDOWS_INSTALLER=&quot;#0&quot; OR APP_WINDOWS_INSTALLER32=&quot;#0&quot;)'
    sustituir(arbol, wxs, r'^\s*<Show Dialog="UI_AnotherAppDialog"[^\n]*\n', "",
              que="sin el aviso vacío de «otra instalación»")
    orden = ('"[System64Folder]cmd.exe" /d /c ""[System64Folder]reg.exe" delete '
             '"HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\$(var.Product)" /f'
             ' &amp; del /f /q "[DesktopFolder]$(var.Product).lnk"'
             ' &amp; del /f /q "[StartupFolder]$(var.Product) Tray.lnk"'
             ' &amp; if exist "[ProgramMenuFolder]$(var.Product)\\*" rd /s /q "[ProgramMenuFolder]$(var.Product)"'
             ' &amp; "[System64Folder]taskkill.exe" /F /IM $(var.Product).exe'
             ' &amp; "[System64Folder]taskkill.exe" /F /IM RuntimeBroker_rustdesk.exe'
             ' &amp; "[System64Folder]PING.EXE" -n 3 127.0.0.1'
             ' &amp; if exist "[INSTALLFOLDER_INNER]$(var.Product).exe" rd /s /q "[INSTALLFOLDER_INNER]."'
             ' &amp; exit /b 0"')
    accion = ("\t\t<CustomAction Id=\"ProetiQuitaInstalacionExe\" Directory=\"System64Folder\" "
              "ExeCommand='" + orden + "' Execute=\"deferred\" Impersonate=\"no\" Return=\"ignore\" />\n")
    sustituir(arbol, wxs, r'^\s*<CustomAction Id="BlockSelfInstalledApp"[^\n]*\n',
              lambda m: accion, que="acción que quita la instalación .exe")
    sustituir(arbol, wxs, r'^(\s*)<Custom Action="BlockSelfInstalledApp"[^\n]*\n',
              lambda m: m.group(1) + '<Custom Action="ProetiQuitaInstalacionExe" After="RemoveFiles" Condition="' + cond + '" />\n',
              que="se ejecuta antes de copiar, en vez de bloquear")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arbol")
    ap.add_argument("--version", required=True)
    ap.add_argument("--revision", required=True)
    a = ap.parse_args()
    arbol = pathlib.Path(a.arbol).resolve()

    print(f"PROETI Asistencia r{a.revision} sobre RustDesk {a.version}")
    try:
        cambios_de_codigo(arbol)
        sesion_en_la_cabecera(arbol)
        estetica_proeti(arbol)
        msi_sustituye_exe(arbol)
        imagenes(arbol)
        workflows(arbol, a.version, a.revision)
    except NoEncaja as e:
        print(f"\nERROR: el branding ya no encaja en RustDesk {a.version}: {e}", file=sys.stderr)
        print("Hay que adaptar scripts/aplicar_branding.py a esta versión.", file=sys.stderr)
        sys.exit(1)

    (arbol / "proeti").mkdir(exist_ok=True)
    shutil.copyfile(RAIZ / "scripts" / "servidor.py", arbol / "proeti" / "servidor.py")
    (arbol / "proeti" / "LEEME.md").write_text(
        f"# PROETI Asistencia r{a.revision}\n\n"
        f"Código de RustDesk {a.version} (https://github.com/rustdesk/rustdesk, AGPL-3.0)\n"
        "con la imagen de PROETI aplicada por `scripts/aplicar_branding.py`\n"
        "(rama `main` de este mismo repositorio).\n",
        encoding="utf-8", newline="\n")
    print("Hecho.")


if __name__ == "__main__":
    main()
