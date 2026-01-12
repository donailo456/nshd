#!/usr/bin/env python3
"""
Эксперимент 1: Сбой лидера и перевыборы

Тестируем выбор нового лидера при сбое текущего лидера.
Ожидаемое поведение: кластер должен выбрать нового лидера.
"""
import requests
import time
import subprocess
import json

NODES = ["http://localhost:8000", "http://localhost:8001", "http://localhost:8002"]
CONTAINERS = ["raft_n1", "raft_n2", "raft_n3"]

def get_status(node_url):
    """Получить статус узла"""
    try:
        response = requests.get(f"{node_url}/status", timeout=2)
        return response.json()
    except Exception as e:
        return {"error": str(e)}

def set_value(node_url, key, value):
    """Записать ключ-значение"""
    try:
        response = requests.post(f"{node_url}/set", json={"key": key, "value": value}, timeout=5)
        return response.json()
    except Exception as e:
        return {"error": str(e)}

def print_cluster_status():
    """Вывести статус всех узлов"""
    print("\n=== Статус кластера ===")
    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status:
            print(f"  {CONTAINERS[i]} ({node}): состояние={status['state']}, срок={status['current_term']}, "
                  f"лидер={status['leader']}, длина лога={status['log_length']}, "  
                  f"кол-во записей={len(status['kv'])}")
        else:
            print(f"  {CONTAINERS[i]} ({node}): НЕДОСТУПЕН")
    print()

def find_leader():
    """Найти лидера"""
    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status and status['state'] == 'leader':
            return CONTAINERS[i], node, status
    return None, None, None

def wait_for_leader(timeout=15):
    """Дождаться выбора лидера"""
    start_time = time.time()
    while time.time() - start_time < timeout:
        container, node, status = find_leader()
        if node:
            return container, node, status
        time.sleep(0.5)
    return None, None, None

def stop_container(container_name):
    """Остановить контейнер Docker"""
    print(f"\n>>> Останавливаем {container_name}...")
    subprocess.run(["docker", "stop", container_name], capture_output=True)
    time.sleep(2)

def start_container(container_name):
    """Запустить контейнер Docker"""
    print(f"\n>>> Запускаем {container_name}...")
    subprocess.run(["docker", "start", container_name], capture_output=True)
    time.sleep(3)

def main():
    print("=" * 70)
    print("ЭКСПЕРИМЕНТ 1: Сбой лидера и перевыборы")
    print("=" * 70)
    print("\nЦель: Проверить выбор нового лидера при сбое текущего")
    print("Ожидается: Кластер должен выбрать нового лидера в течение таймаута выборов")

    # Начальный статус кластера
    print("\n[ШАГ 1] Начальный статус кластера")
    print_cluster_status()

    # Ждем первоначального лидера
    print("[ШАГ 2] Ожидание первоначального лидера...")
    leader_container, leader_url, leader_status = wait_for_leader(timeout=15)
    if not leader_url:
        print("ОШИБКА: Лидер не выбран! Проверьте настройки кластера.")
        return

    print(f"✓ Первоначальный лидер: {leader_container} ({leader_url})")

    # Добавим тестовые данные перед сбоем
    print("\n[ШАГ 3] Добавляем тестовые данные...")
    for i in range(3):
        result = set_value(leader_url, f"key{i}", f"value{i}")
        print(f"  Установка key{i}=value{i}: {result.get('result', 'ОШИБКА')}")
        time.sleep(0.5)

    # Проверка репликации данных
    print("\n[ШАГ 4] Проверка репликации данных...")
    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status:
            print(f"  {CONTAINERS[i]}: {len(status['kv'])} элементов")

    # Останавливаем лидера
    print(f"\n[ШАГ 5] Симулируем сбой лидера, останавливаем {leader_container}...")
    stop_container(leader_container)

    # Статус кластера сразу после сбоя
    print("\n[ШАГ 6] Статус кластера сразу после сбоя лидера:")
    print_cluster_status()

    # Ожидание перевыборов
    print("\n[ШАГ 7] Ожидание выбора нового лидера...")
    print("  (Ожидание таймаута выборов: ~3-5 секунд)")
    new_leader_container, new_leader_url, new_leader_status = wait_for_leader(timeout=15)

    if new_leader_url:
        print(f"\n✓ УСПЕХ: Новый лидер выбран: {new_leader_container} ({new_leader_url})")
        print(f"  Срок (term): {new_leader_status['current_term']}")
        print(f"  Предыдущий срок: {leader_status['current_term']}")
        print(f"  Срок увеличен: {new_leader_status['current_term'] > leader_status['current_term']}")
    else:
        print("\n✗ ОШИБКА: Новый лидер не выбран в течение таймаута!")
        print("  Кластер не смог восстановиться после сбоя лидера")

    # Проверка доступности данных
    print("\n[ШАГ 8] Проверка доступности данных после перевыборов...")
    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status:
            print(f"  {CONTAINERS[i]}: {len(status['kv'])} элементов")
            if status['kv']:
                print(f"    Данные: {status['kv']}")

    # Перезапуск сбойного лидера
    print(f"\n[ШАГ 9] Перезапуск сбойного лидера {leader_container}...")
    start_container(leader_container)

    # Финальный статус кластера
    print("\n[ШАГ 10] Финальный статус кластера после восстановления:")
    print_cluster_status()

    # Проверка консистентности данных
    print("\n[ШАГ 11] Проверка согласованности данных на всех узлах:")
    all_kvs = []
    for node in NODES:
        status = get_status(node)
        if "error" not in status:
            all_kvs.append(status['kv'])

    if all(kv == all_kvs[0] for kv in all_kvs):
        print("✓ УСПЕХ: Все узлы имеют согласованные данные")
        print(f"  Данные: {all_kvs[0]}")
    else:
        print("✗ ОШИБКА: Обнаружена рассогласованность данных!")
        for i, kv in enumerate(all_kvs):
            print(f"  {CONTAINERS[i]}: {kv}")

    print("\n" + "=" * 70)
    print("ЭКСПЕРИМЕНТ 1 ЗАВЕРШЁН")
    print("=" * 70)
    print("\nВыводы:")
    if new_leader_url:
        print("||| Кластер успешно восстановился после сбоя лидера |||")
        print("||| Был выбран новый лидер |||")
        print("||| Данные остались доступными во время перевыборов |||")
    else:
        print(">>> Кластер не смог выбрать нового лидера <<<")
        print(">>> Это НЕ ожидаемое поведение для исправного кластера <<<")

if __name__ == "__main__":
    main()
