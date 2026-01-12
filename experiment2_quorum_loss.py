#!/usr/bin/env python3
"""
Эксперимент 2: Потеря кворума

Проверяем поведение кластера при потере кворума.
Ожидаемое поведение: кластер не может обрабатывать записи без кворума.
Когда кворум восстанавливается, кластер должен восстановиться.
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
    available = 0
    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status:
            available += 1
            print(f"  {CONTAINERS[i]} ({node}): состояние={status['state']}, срок={status['current_term']}, "
                  f"лидер={status['leader']}, длина лога={status['log_length']}")
        else:
            print(f"  {CONTAINERS[i]} ({node}): НЕДОСТУПЕН")
    print(f"  Доступных узлов: {available}/3")
    print(f"  Кворум (большинство): {3 // 2 + 1} узлов необходимо")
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

def count_available_nodes():
    """Посчитать доступные узлы"""
    count = 0
    for node in NODES:
        status = get_status(node)
        if "error" not in status:
            count += 1
    return count

def main():
    print("=" * 70)
    print("ЭКСПЕРИМЕНТ 2: Потеря кворума и восстановление")
    print("=" * 70)
    print("\nЦель: Проверить поведение кластера при потере кворума")
    print("Ожидается: Без кворума записи не проходят")
    print("           После восстановления кворума кластер должен восстановиться")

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
    print(f"  Срок (term): {leader_status['current_term']}")

    # Добавляем начальные данные
    print("\n[ШАГ 3] Добавляем начальные данные...")
    for i in range(3):
        result = set_value(leader_url, f"key{i}", f"value{i}")
        print(f"  Установка key{i}=value{i}: {result.get('result', 'ОШИБКА')}")
        time.sleep(0.5)

    # Тест 1: Остановить 1 узел (кворум сохраняется)
    print("\n" + "=" * 70)
    print("ТЕСТ 1: Остановка 1 узла (кворум сохраняется)")
    print("=" * 70)

    # Найти не-лидера
    non_leader_container = None
    non_leader_url = None
    for i, container in enumerate(CONTAINERS):
        if container != leader_container:
            status = get_status(NODES[i])
            if "error" not in status:
                non_leader_container = container
                non_leader_url = NODES[i]
                break

    if non_leader_container:
        print(f"\n[ШАГ 4] Останавливаем один узел: {non_leader_container}")
        stop_container(non_leader_container)
        print_cluster_status()

        available = count_available_nodes()
        print(f"\nДоступные узлы: {available}/3")
        print(f"Кворум сохранен: {available >= 2}")

        if available >= 2:
            print("\n[ШАГ 5] Проверка записи с 2/3 узлами...")
            result = set_value(leader_url, "test_key_1", "test_value_1")
            print(f"  Результат записи: {result}")
            if result.get('result') == 'ok':
                print("Success: Запись прошла с кворумом")
            else:
                print("FatalError: Запись не прошла, хотя кворум есть")
    else:
        print("  Нет доступного не-лидера")

    # Тест 2: Остановить ещё один узел (кворум потерян)
    print("\n" + "=" * 70)
    print("ТЕСТ 2: Остановка 2 узлов (потеря кворума)")
    print("=" * 70)

    # Найти лидера снова (он мог измениться)
    leader_container, leader_url, leader_status = find_leader()

    # Остановить ещё один узел
    if leader_container and non_leader_container:
        # Найти третий узел
        third_container = None
        for container in CONTAINERS:
            if container != leader_container and container != non_leader_container:
                third_container = container
                break

        if third_container:
            print(f"\n[ШАГ 6] Останавливаем второй узел: {third_container}")
            stop_container(third_container)
            print_cluster_status()

            available = count_available_nodes()
            print(f"\nДоступные узлы: {available}/3")
            print(f"Кворум потерян: {available < 2}")

            # Попытка записи — должна провалиться
            print("\n[ШАГ 7] Проверка записи без кворума...")
            result = set_value(leader_url, "test_key_2", "test_value_2")
            print(f"  Результат записи: {result}")

            if result.get('result') == 'failed' or result.get('error'):
                print("  ✓ ОЖИДАЕМО: Запись не прошла без кворума")
            else:
                print("  ✗ НЕОЖИДАННО: Запись прошла без кворума!")

            # Проверяем доступность данных
            print("\n[ШАГ 8] Проверка доступности данных...")
            status = get_status(leader_url)
            if "error" not in status:
                print(f"  Доступные данные: {status['kv']}")
                print("Данные читаемы на оставшемся узле")

    # Тест 3: Восстановление кворума
    print("\n" + "=" * 70)
    print("ТЕСТ 3: Восстановление кворума")
    print("=" * 70)

    print("\n[ШАГ 9] Перезапуск остановленных узлов...")
    if non_leader_container:
        start_container(non_leader_container)
    if third_container:
        start_container(third_container)

    print_cluster_status()

    # Ждем выбора лидера
    print("\n[ШАГ 10] Ожидание восстановления кластера...")
    leader_container, leader_url, leader_status = wait_for_leader(timeout=20)

    if leader_url:
        print(f"\n Success: Кластер восстановился")
        print(f"  Новый лидер: {leader_container}")
        print(f"  Срок (term): {leader_status['current_term']}")
    else:
        print("\n FatalError: Кластер не восстановился")

    # Проверка записи после восстановления
    if leader_url:
        print("\n[ШАГ 11] Проверка записи после восстановления кворума...")
        result = set_value(leader_url, "recovery_key", "recovery_value")
        print(f"  Результат записи: {result}")

        if result.get('result') == 'ok':
            print("Success: Записи работают после восстановления кворума")
        else:
            print("FatalError: Записи всё ещё не проходят")

    # Финальный статус
    print("\n[ШАГ 12] Финальный статус кластера:")
    print_cluster_status()

    print("\n" + "=" * 70)
    print("ЭКСПЕРИМЕНТ 2 ЗАВЕРШЁН")
    print("=" * 70)
    print("\nВыводы:")
    print("1. При 2/3 узлах (кворум сохранён):")
    print("   - Кластер может обрабатывать записи")
    print("2. При 1/3 узлах (кворум потерян):")
    print("   - Кластер НЕ может обрабатывать записи")
    print("   - Данные остаются читаемыми на доступных узлах")
    print("3. После восстановления кворума:")
    print("   - Кластер восстанавливается и снова может обрабатывать записи")
    print("\nЭто ПРАВИЛЬНОЕ поведение для распределённой системы!")

if __name__ == "__main__":
    main()
