# file: docs/RPI_SETUP.md
# Raspberry Pi Setup

## 1) OS & Packages
    sudo apt update
    sudo apt install -y python3-venv can-utils git

## 2) Enable SocketCAN (example MCP2515 HAT)
Edit /boot/firmware/config.txt (or /boot/config.txt on older images):

    dtparam=spi=on
    dtoverlay=mcp2515-can0,oscillator=16000000,interrupt=25
    dtoverlay=spi-bcm2835

Reboot, then:

    sudo ip link set can0 up type can bitrate 500000
    ip -details -statistics link show can0

## 3) Project Environment
    git clone <your repo> lirac && cd lirac
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    # set CONTROLLER_MODE=HW, CAN_IFACE=can0, UART_PORT=/dev/ttyAMA0

## 4) Systemd Services
Create /etc/systemd/system/lirac-worker.service:

    [Unit]
    Description=LIRAC Controller Worker
    After=network.target

    [Service]
    User=pi
    WorkingDirectory=/home/pi/lirac
    Environment=CONTROLLER_MODE=HW
    ExecStart=/home/pi/lirac/.venv/bin/python -m controller.workers.main
    Restart=always

    [Install]
    WantedBy=multi-user.target

(Optional) create lirac-web.service for gunicorn if deploying Django on the Pi.

Enable:

    sudo systemctl daemon-reload
    sudo systemctl enable --now lirac-worker
    # sudo systemctl enable --now lirac-web

## 5) Logs
    journalctl -u lirac-worker -f
