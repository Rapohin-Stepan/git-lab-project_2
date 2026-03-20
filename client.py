import socket
import base64
import os

# Конфигурация
HOST = '192.0.0.1'
PORT = 5000
BUFFER_SIZE = 4096


def send_command(sock, command):
    """Отправка команды с переводом строки"""
    sock.sendall((command + '\n').encode('utf-8'))


def recv_line(sock):
    """Получение строки до \n"""
    data = b""
    while True:
        chunk = sock.recv(1)
        if not chunk:
            raise ConnectionError("Соединение разорвано")
        if chunk == b'\n':
            break
        data += chunk
    return data.decode('utf-8').strip()


def upload_file(sock, filepath):
    if not os.path.exists(filepath):
        print("[-] Файл не найден локально.")
        return

    filename = os.path.basename(filepath)
    send_command(sock, f"UPLOAD {filename}")

    # Ждем подтверждения готовности
    response = recv_line(sock)
    if response != "READY":
        print(f"[-] Ошибка сервера: {response}")
        return

    # Читаем и кодируем файл
    try:
        with open(filepath, 'rb') as f:
            file_data = f.read()
        encoded_data = base64.b64encode(file_data).decode('utf-8')

        # Отправляем данные (добавляем \n в конце как маркер конца строки)
        sock.sendall((encoded_data + '\n').encode('utf-8'))

        # Ждем итог
        result = recv_line(sock)
        if result == "OK":
            print(f"[+] Файл {filename} успешно загружен.")
        else:
            print(f"[-] Ошибка загрузки: {result}")
    except Exception as e:
        print(f"[-] Ошибка чтения файла: {e}")


def download_file(sock, filename):
    send_command(sock, f"DOWNLOAD {filename}")

    # Первая строка может быть ошибкой или началом данных
    response = recv_line(sock)

    if response.startswith("ERROR"):
        print(f"[-] {response}")
        return
    elif response.startswith("FILE_DATA"):
        # Извлекаем Base64 контент (убираем префикс "FILE_DATA ")
        content_b64 = response[10:].strip()

        # Получаем финальный статус (OK)
        status = recv_line(sock)

        if status == "OK":
            try:
                file_data = base64.b64decode(content_b64)
                with open(filename, 'wb') as f:
                    f.write(file_data)
                print(f"[+] Файл {filename} успешно скачан.")
            except Exception as e:
                print(f"[-] Ошибка сохранения файла: {e}")
        else:
            print(f"[-] Ошибка протокола при скачивании: {status}")
    else:
        print(f"[-] Неожиданный ответ: {response}")


def list_files(sock):
    send_command(sock, "LIST")
    response = recv_line(sock)
    if response.startswith("FILE_LIST"):
        import json
        files = json.loads(response[10:])
        print("\n--- Файлы на сервере ---")
        if not files:
            print("(пусто)")
        for f in files:
            print(f"- {f}")
        print("------------------------\n")
    else:
        print(f"[-] Ошибка: {response}")


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:
        print(f"[*] Подключение к {HOST}:{PORT}...")
        sock.connect((HOST, PORT))
        print("[+] Подключено! Введите 'help' для команд.\n")

        while True:
            try:
                cmd = input("client> ").strip()
                if not cmd:
                    continue

                if cmd.lower() == 'exit' or cmd.lower() == 'quit':
                    send_command(sock, "QUIT")
                    recv_line(sock)
                    print("[*] Отключение...\n[*] Завершено!")
                    break

                elif cmd.lower() == 'help':
                    print("Команды:")
                    print("  list                - Показать файлы на сервере")
                    print("  upload <path>       - Загрузить файл на сервер")
                    print("  download <name>     - Скачать файл с сервера")
                    print("  exit                - Выйти из клиента")

                elif cmd.startswith('upload '):
                    filepath = cmd[7:].strip()
                    upload_file(sock, filepath)

                elif cmd.startswith('download '):
                    filename = cmd[9:].strip()
                    download_file(sock, filename)

                elif cmd.lower() == 'list':
                    list_files(sock)

                else:
                    print("[-] Неизвестная команда. Введите 'help'.")

            except ConnectionError as e:
                print(f"\n[-] {e}")
                break
            except KeyboardInterrupt:
                print("\n[*] Прервано пользователем.")
                break

    except ConnectionRefusedError:
        print("[-] Не удалось подключиться. Сервер недоступен.")
    except Exception as e:
        print(f"[-] Ошибка клиента: {e}")
    finally:
        sock.close()


if __name__ == "__main__":
    main()