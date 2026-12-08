# MonkeyPeek

Piloto de observabilidad y reinicio remoto para sorters de CEDIS.

## Que es esto

Una prueba de concepto para validar el patron de comunicacion antes de
tocar hardware industrial real:

- Un ESP32 simula las senales de un sorter (boton = falla, LED = estado
  del motor, rele = accion de reset).
- Manda telemetria por WiFi a un backend FastAPI cada pocos segundos.
- El backend guarda el historial en SQLite y expone un dashboard web
  (HTMX + Tailwind) donde se ve el estado en vivo y se puede pedir un
  reinicio remoto.
- El ESP32 hace polling: en cada telemetria pregunta si hay un comando
  pendiente, lo ejecuta, y confirma (ack) al backend.

## Estructura

```
backend/
  app.py                 FastAPI: endpoints de telemetria, comandos y dashboard
  db.py                  Acceso a SQLite (sin ORM, YAGNI para un piloto)
  templates/
    dashboard.html       Pagina principal
    _sorters_table.html  Fragmento HTMX que se refresca cada 2s
  requirements.txt
firmware/
  monkeypeek_sorter/
    monkeypeek_sorter.ino  Sketch del ESP32
```

## Como correr el backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Abre `http://localhost:8000` en el navegador.

## Hardware del piloto

Kit usado: cualquier ESP32-WROOM-32 en formato DevKit de 30/38 pines,
el estandar de la industria. Chip USB-serial: si es **CP2102**, macOS
Catalina en adelante ya trae el driver Silicon Labs integrado, no hace
falta instalar nada. Para confirmar que la Mac lo reconocio, conecta
por USB y corre:

```bash
ls /dev/cu.*
```

Deberias ver algo como `/dev/cu.SLAB_USBtoUART` o
`/dev/cu.usbserial-XXXX` en la lista. Si en vez de CP2102 te toca un
lote con CH340/CH340G, necesitas instalar el driver de WCH aparte.

## Como correr el firmware

1. Abre `firmware/monkeypeek_sorter/monkeypeek_sorter.ino` en Arduino IDE (o PlatformIO).
2. Instala las librerias: `ArduinoJson` (por Benoit Blanchon).
3. Selecciona tu board ESP32 en el IDE.
4. Edita en el sketch:
   - `WIFI_SSID` / `WIFI_PASSWORD`
   - `SERVER_BASE_URL` -> la IP de la maquina donde corre el backend
     (debe ser alcanzable desde la red donde este el ESP32)
5. Conecta:
   - Boton entre el pin 15 y GND (simula falla al presionarlo)
   - LED en el pin 2 (o usa el LED integrado de la board)
   - Modulo de rele en el pin 4 (simula la accion de reset)
   - Fotocelda en el pin 18, PIR en el pin 19, buzzer activo en el pin 21
6. Sube el sketch y abre el Monitor Serial a 115200 baudios para ver logs.

## Disclaimer de seguridad (leer antes de llevar esto a un sorter real)

Este piloto es solo para validar el patron de software. Antes de
conectar cualquier cosa a un sorter de produccion:

- El "reinicio remoto" debe pasar por revision de Automatizacion/OT y
  EHS (normas de bloqueo/etiquetado, deteccion de area despejada, etc.).
- Un reinicio remoto NUNCA debe poder puentear un paro de emergencia
  (e-stop).
- Preferir, cuando exista, la interfaz de reinicio remoto soportada por
  el fabricante del sorter (via PLC/SCADA) en vez de cablear un rele
  externo por nuestra cuenta.
- La red donde viva el dispositivo IoT deberia estar segmentada
  (VLAN de OT) y no compartir red con sistemas corporativos sensibles.

## Siguientes pasos sugeridos

- Reemplazar polling por MQTT si se escala a multiples sorters/CEDIS.
- Migrar SQLite a una base compartida si hay mas de un backend.
- Desplegar el backend en un servicio cloud (Render, Fly.io, un VPS,
  etc.) cuando deje de ser un piloto de escritorio.
