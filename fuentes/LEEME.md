# Fuentes de la imagen

`icono.svg` es el dibujo del que salen los PNG e ICO de `branding/res/` y
`branding/flutter/assets/icon.png`. Va aquí y no en `branding/`: todo lo de
`branding/` se copia al árbol de RustDesk y `sincronizar.sh` lo añade uno a uno.

Al cambiar el icono, `branding/flutter/windows/runner/resources/app_icon.ico` tiene
que ser **una copia exacta** de `branding/res/icon.ico`: el primero es el del programa
instalado en Windows y el segundo el del instalador. `aplicar_branding.py` se para si
no coinciden (en la r7 se quedó el viejo en el programa instalado).
