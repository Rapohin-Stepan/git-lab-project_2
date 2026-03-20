import socket
import threading
import os
import base64
import signal
import json

# Конфигурация
HOST = '192.0.0.1'
PORT = 5000
STORAGE_DIR = 'server_storage'
server_socket = None
BUFFER_SIZE = 4096

# Глобальный флаг для завершения работы
shutdown_flag = False


def ensure_storage_dir():
    if not os.path.exists(STORAGE_DIR):
        os.makedirs(STORAGE_DIR)


def handle_client(conn, addr):
    """Обработка подключенного клиента в отдельном потоке"""
    print(f"[+] Подключен клиент: {addr}")
    conn.settimeout(5.0)  # Таймаут на чтение для возможности проверки флага выхода

    try:
        while not shutdown_flag:
            try:
                # Получаем команду (строка до \n)
                data = conn.recv(BUFFER_SIZE).decode('utf-8').strip()
                if not data:
                    break  # Клиент отключился

                parts = data.split(' ', 1)
                command = parts[0].upper()
                args = parts[1] if len(parts) > 1 else ""

                if command == 'LIST':
                    files = os.listdir(STORAGE_DIR)
                    response = f"FILE_LIST {json.dumps(files)}"
                    conn.sendall((response + '\n').encode('utf-8'))

                elif command == 'UPLOAD':
                    filename = os.path.basename(args.strip())  # Оставит только имя файла, убрав пути
                    if not filename:
                        conn.sendall("ERROR Filename required\n".encode('utf-8'))
                        continue

                    conn.sendall("READY\n".encode('utf-8'))

                    # Ожидаем данные файла (Base64 строка)
                    # Для простоты считаем, что клиент шлет данные одним блоком или по частям до маркера
                    # В данном протоколе клиент шлет строку Base64, завершающуюся \n
                    file_content_encoded = ""
                    while True:
                        chunk = conn.recv(BUFFER_SIZE).decode('utf-8')
                        if not chunk:
                            break
                        file_content_encoded += chunk
                        if chunk.endswith('\n'):
                            break

                    file_content_encoded = file_content_encoded.strip()

                    try:
                        file_data = base64.b64decode(file_content_encoded)
                        filepath = os.path.join(STORAGE_DIR, filename)
                        with open(filepath, 'wb') as f:
                            f.write(file_data)
                        conn.sendall("OK\n".encode('utf-8'))
                        print(f"[+] Файл сохранен: {filename}")
                    except Exception as e:
                        conn.sendall(f"ERROR Save failed: {str(e)}\n".encode('utf-8'))

                elif command == 'DOWNLOAD':
                    filename = args.strip()
                    filepath = os.path.join(STORAGE_DIR, filename)

                    if os.path.exists(filepath):
                        try:
                            with open(filepath, 'rb') as f:
                                file_data = f.read()
                            encoded_data = base64.b64encode(file_data).decode('utf-8')
                            # Отправляем частями, если файл большой, но для простоты отправим строкой
                            # Добавляем маркер конца, чтобы клиент понял, что данные кончились
                            conn.sendall(f"FILE_DATA {encoded_data}\n".encode('utf-8'))
                            conn.sendall("OK\n".encode('utf-8'))
                        except Exception as e:
                            conn.sendall(f"ERROR Read failed: {str(e)}\n".encode('utf-8'))
                    else:
                        conn.sendall("ERROR File not found\n".encode('utf-8'))

                elif command == 'QUIT':
                    conn.sendall("OK\n".encode('utf-8'))
                    break

                else:
                    conn.sendall("ERROR Unknown command\n".encode('utf-8'))

            except socket.timeout:
                continue  # Продолжаем цикл, проверяя shutdown_flag
            except ConnectionResetError:
                break
            except Exception as e:
                print(f"[-] Ошибка обработки клиента {addr}: {e}")
                break

    finally:
        conn.close()
        print(f"[-] Клиент отключен: {addr}")


def signal_handler(sig, frame):
    """Обработчик сигнала для корректного завершения"""
    global shutdown_flag
    print("\n[*] Получен сигнал завершения. Остановка сервера...")
    shutdown_flag = True


def server_console_input():
    """Поток для ввода команд администратора прямо в окне сервера"""
    global shutdown_flag
    print("[*] Консоль администратора активна. Введите 'help' для команд.")
    while not shutdown_flag:
        try:
            cmd = input("admin> ").strip().lower()

            if cmd == 'help':
                print("  list  - Показать файлы в хранилище")
                print("  count - Количество файлов")
                print("  exit  - Остановить сервер")


            elif cmd == 'list':
                try:
                    files = os.listdir(STORAGE_DIR)
                    print(f"--- Файлов в хранилище: {len(files)} ---")
                    for f in files:
                        path = os.path.join(STORAGE_DIR, f)
                        try:
                            size = os.path.getsize(path)
                            print(f"  {f} ({size} байт)")
                        except FileNotFoundError:
                            print(f"  {f} (файл недоступен)")
                        except PermissionError:
                            print(f"  {f} (нет прав доступа)")
                    print("-----------------------------------------")
                except Exception as e:
                    print(f"[-] Ошибка чтения директории: {e}")

            elif cmd == 'count':
                files = os.listdir(STORAGE_DIR)
                print(f"Всего файлов: {len(files)}")


            elif cmd == 'exit':
                print("[*] Команда выхода получена...")
                shutdown_flag = True
                if server_socket:  # Закрываем сокет, чтобы разблокировать accept()
                    try:
                        server_socket.close()
                    except:
                        pass
                break

            elif cmd == '':
                continue

            else:
                print("[-] Неизвестная команда. Введите 'help'.")

        except Exception as e:
            # Ошибка может возникнуть при завершении работы
            break


def main():
    global server_socket
    ensure_storage_dir()

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server_socket.bind((HOST, PORT))
        server_socket.listen(5)
        server_socket.settimeout(1.0)  # Таймаут для accept, чтобы проверять флаг shutdown
        print(f"[*] Сервер запущен на {HOST}:{PORT}")

        console_thread = threading.Thread(target=server_console_input, daemon=True)
        console_thread.start()

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        threads = []

        while not shutdown_flag:
            try:
                conn, addr = server_socket.accept()
                t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
                t.start()
                threads.append(t)
            except socket.timeout:
                continue
            except OSError:
                # Сокет закрыт
                break

        # Ожидание завершения потоков (необязательно для daemon, но хорошо для чистоты)
        for t in threads:
            t.join(timeout=1)

    except Exception as e:
        print(f"[-] Критическая ошибка сервера: {e}")
    finally:
        server_socket.close()
        print("[*] Сервер остановлен.")


if __name__ == "__main__":
    main()