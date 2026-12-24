import socket
import struct
import time

IP = "127.0.0.1"
PORTA = 9000
SENHA = b"asd"
DISPLAY_NAME = b"ACC_Coach"
COMMAND_PW = b""

# Tipos de mensagem do protocolo oficial de Broadcasting do ACC
MSG_REGISTER = 1
MSG_REALTIME_UPDATE = 2
MSG_REALTIME_CAR_UPDATE = 3
MSG_ENTRY_LIST = 4
MSG_ENTRY_LIST_CAR = 6

def empacotar_string(b):
    return struct.pack("<H", len(b)) + b

def ler_string(data, offset):
    tamanho = struct.unpack_from("<H", data, offset)[0]
    offset += 2
    texto = data[offset:offset + tamanho].decode("utf-8", errors="ignore")
    return texto, offset + tamanho

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2.0)

    # Registra na Broadcasting API do ACC (intervalo de 250ms)
    pacote_reg = (
        struct.pack("<BB", MSG_REGISTER, 4) +
        empacotar_string(DISPLAY_NAME) +
        empacotar_string(SENHA) +
        struct.pack("<i", 250) +
        empacotar_string(COMMAND_PW)
    )

    print("Conectando ao ACC na porta 9000...")
    sock.sendto(pacote_reg, (IP, PORTA))

    try:
        while True:
            try:
                data, _ = sock.recvfrom(4096)
            except socket.timeout:
                print("Aguardando dados do ACC... (verifique se o jogo esta aberto na pista)")
                sock.sendto(pacote_reg, (IP, PORTA))
                continue

            msg_type = data[0]
            if msg_type == MSG_REALTIME_UPDATE:
                print("-> Conectado! Recebendo atualizacoes da sessao em tempo real.")
            elif msg_type == MSG_REALTIME_CAR_UPDATE:
                car_idx = struct.unpack_from("<H", data, 1)[0]
                driver_idx = struct.unpack_from("<H", data, 3)[0]
                driver_count = data[5]
                gear = data[6]
                world_pos_x, world_pos_y, yaw = struct.unpack_from("<fff", data, 7)
                car_loc = data[19]
                kmh = struct.unpack_from("<H", data, 20)[0]
                posicao = struct.unpack_from("<H", data, 22)[0]
                cup_pos = struct.unpack_from("<H", data, 24)[0]
                track_pos = struct.unpack_from("<H", data, 26)[0]
                spline_pos = struct.unpack_from("<f", data, 28)[0]
                laps = struct.unpack_from("<H", data, 32)[0]
                delta = struct.unpack_from("<i", data, 34)[0]
                print(f"Carro #{car_idx:02d} | Pos: {posicao:2d} | Volta: {laps:2d} | Spline: {spline_pos:.3f} | {kmh:3d} km/h")
    except KeyboardInterrupt:
        print("\nTeste encerrado.")
    finally:
        sock.close()

if __name__ == "__main__":
    main()