"""Órdenes manuales al SCARA por el puente Wi-Fi del ESP32."""
import argparse
import math
import socket


def _enviar(orden, host):
    with socket.create_connection((host, 4210), timeout=3) as conexion:
        conexion.sendall((orden + "\n").encode("ascii"))
        with conexion.makefile("rb") as entrada:
            respuesta = entrada.readline(128).decode("ascii").strip()
    if respuesta != "FWDCMD1," + orden:
        raise RuntimeError(f"Reenvío sin confirmar: {respuesta!r}")
    return respuesta


def enviar_articulaciones(q1_grados, q2_grados, host="192.168.4.1"):
    for valor, minimo, maximo in ((q1_grados, 0, 175), (q2_grados, -150, 0)):
        if not math.isfinite(valor) or not minimo <= valor <= maximo:
            raise ValueError(f"Ángulo {valor} fuera de [{minimo}, {maximo}] grados")
    return _enviar(f"JOINT1,{round(q1_grados * 100)},{round(q2_grados * 100)}", host)


def enviar_homing(host="192.168.4.1"):
    return _enviar("HOME1", host)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="192.168.4.1")
    accion = parser.add_mutually_exclusive_group(required=True)
    accion.add_argument("--homing", action="store_true")
    accion.add_argument("--mover", type=float, nargs=2, metavar=("Q1", "Q2"))
    args = parser.parse_args()
    try:
        print(enviar_homing(args.host) if args.homing else
              enviar_articulaciones(*args.mover, host=args.host))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
