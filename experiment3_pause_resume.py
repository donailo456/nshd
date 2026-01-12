#!/usr/bin/env python3
"""
Эксперимент 3: Пауза и восстановление контейнеров

проверям поведение кластера при приостановке и восстановлении контейнеров.
Ожидаемое поведение: кластер должен восстановиться после возобновления работы контейнеров.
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
                  f"лидер={status['leader']}, длина лога={status['log_length']}"
                  f" кол-во записей={len(status['kv'])}")
        else:
            print(f"  {CONTAINERS[i]} ({node}): НЕ ОТВЕЧАЕТ / ПРИОСТАНОВЛЕН")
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

def pause_container(container_name):
    """Приостановить контейнер Docker"""
    print(f"\n>>> Приостанавливаем {container_name}...")
    subprocess.run(["docker", "pause", container_name], capture_output=True)
    time.sleep(2)

def unpause_container(container_name):
    """Возобновить контейнер Docker"""
    print(f"\n>>> Возобновляем {container_name}...")
    subprocess.run(["docker", "unpause", container_name], capture_output=True)
    time.sleep(3)

def main():
    print("=" * 70)
    print("ЭКСПЕРИМЕНТ 3: Пауза и восстановление контейнеров")
    print("=" * 70)
    print("\nЦель: Проверить поведение кластера при приостановке/возобновлении контейнеров")
    print("Ожидается: Кластер должен восстановиться после возобновления работы контейнеров")
    print("Примечание: Пауза симулирует временный сетевой разрыв или недоступность узла")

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

    # Добавим начальные данные
    print("\n[ШАГ 3] Добавляем начальные данные...")
    for i in range(3):
        result = set_value(leader_url, f"key{i}", f"value{i}")
        print(f"  Установка key{i}=value{i}: {result.get('result', 'ОШИБКА')}")
        time.sleep(0.5)

    # Тест 1: Пауза лидера
    print("\n" + "=" * 70)
    print("ТЕСТ 1: Приостановка лидера")
    print("=" * 70)

    print(f"\n[ШАГ 4] Приостанавливаем контейнер лидера: {leader_container}")
    pause_container(leader_container)

    print("\n[ШАГ 5] Статус кластера после приостановки лидера:")
    print_cluster_status()

    # Ожидаем перевыбор лидера
    print("\n[ШАГ 6] Ожидание выбора нового лидера...")
    new_leader_container, new_leader_url, new_leader_status = wait_for_leader(timeout=15)

    if new_leader_url:
        print(f"\nSuccess: Выбран новый лидер: {new_leader_container}")
        print(f"  Срок (term): {new_leader_status['current_term']}")

        # Тест записи через нового лидера
        print("\n[ШАГ 7] Проверка записи через нового лидера...")
        result = set_value(new_leader_url, "new_leader_key", "new_leader_value")
        print(f"  Результат записи: {result}")
    else:
        print("\n✗ FatallError: Новый лидер не выбран")

    # Тест 2: Возобновление оригинального лидера
    print("\n" + "=" * 70)
    print("ТЕСТ 2: Возобновление приостановленного лидера")
    print("=" * 70)

    print(f"\n[ШАГ 8] Возобновляем оригинального лидера: {leader_container}")
    unpause_container(leader_container)

    print("\n[ШАГ 9] Статус кластера после возобновления:")
    print_cluster_status()

    # Даем время для стабилизации
    time.sleep(3)

    # Проверяем, вернулся ли лидер в роли последователя
    status = get_status(NODES[CONTAINERS.index(leader_container)])
    if "error" not in status:
        print(f"\nSuccess {leader_container} снова онлайн")
        print(f"  Состояние: {status['state']}")
        print(f"  Срок (term): {status['current_term']}")
        print(f"  Признанный лидер: {status['leader']}")

    # Тест 3: Пауза двух узлов (симуляция сетевого разрыва)
    print("\n" + "=" * 70)
    print("ТЕСТ 3: Приостановка нескольких узлов (симуляция сетевого разрыва)")
    print("=" * 70)

    # Найти текущего лидера
    leader_container, leader_url, leader_status = find_leader()

    # Выбираем два узла для приостановки
    nodes_to_pause = []
    for container in CONTAINERS:
        if container != leader_container:
            nodes_to_pause.append(container)
            if len(nodes_to_pause) == 2:
                break

    print(f"\n[ШАГ 10] Приостанавливаем два узла: {nodes_to_pause}")
    for container in nodes_to_pause:
        pause_container(container)

    print("\n[ШАГ 11] Статус кластера после приостановки двух узлов:")
    print_cluster_status()

    # Только лидер должен быть доступен
    print("\n[ШАГ 12] Проверка поведения с 1/3 узлов:")
    result = set_value(leader_url, "lonely_key", "lonely_value")
    print(f"  Попытка записи: {result}")

    if result.get('result') == 'failed' or result.get('error'):
        print("ОЖИДАЕМО: Запись не прошла (нет кворума)")
    else:
        print("НЕОЖИДАННО: Запись прошла без кворума!")

    # Тест 4: Возобновление всех узлов
    print("\n" + "=" * 70)
    print("ТЕСТ 4: Возобновление всех узлов (полное восстановление)")
    print("=" * 70)

    print(f"\n[ШАГ 13] Возобновляем все приостановленные узлы...")
    for container in nodes_to_pause:
        unpause_container(container)

    print("\n[ШАГ 14] Ожидание стабилизации кластера...")
    time.sleep(5)

    print_cluster_status()

    # Ждем стабильного лидера
    print("\n[ШАГ 15] Ожидание стабильного лидера...")
    final_leader_container, final_leader_url, final_leader_status = wait_for_leader(timeout=15)

    if final_leader_url:
        print(f"\n✓ Кластер стабилизировался с лидером: {final_leader_container}")

        # Тест записи после полного восстановления
        print("\n[ШАГ 16] Проверка записи после полного восстановления...")
        result = set_value(final_leader_url, "recovery_key", "recovery_value")
        print(f"  Результат записи: {result}")
    else:
        print("\n✗ Кластер не смог стабилизироваться")

    # Проверка согласованности данных
    print("\n[ШАГ 17] Проверка согласованности данных на всех узлах:")
    all_consistent = True
    reference_kv = None

    for i, node in enumerate(NODES):
        status = get_status(node)
        if "error" not in status:
            print(f"  {CONTAINERS[i]}: {len(status['kv'])} элементов")
            if reference_kv is None:
                reference_kv = status['kv']
            elif status['kv'] != reference_kv:
                all_consistent = False
                print(f"НЕСОГЛАСОВАНО!")

    if all_consistent and reference_kv is not None:
        print("\nSuccess: Все узлы имеют согласованные данные")
        print(f"  Общие данные: {reference_kv}")
    else:
        print("\nВНИМАНИЕ: Обнаружена рассогласованность данных")

    # Финальный статус
    print("\n[ШАГ 18] Финальный статус кластера:")
    print_cluster_status()

    print("\n" + "=" * 70)
    print("ЭКСПЕРИМЕНТ 3 ЗАВЕРШЁН")
    print("=" * 70)
    print("\nВыводы:")
    print("1. При приостановке лидера:")
    print("   - Кластер выбирает нового лидера")
    print("   - Записи продолжаются через нового лидера")
    print("2. При возобновлении приостановленных узлов:")
    print("   - Узлы возвращаются в кластер как последователи")
    print("   - Они синхронизируются с текущим лидером")
    print("3. При потере кворума (2/3 узлов приостановлены):")
    print("   - Кластер не может обрабатывать записи")
    print("   - Данные сохраняются на доступных узлах")
    print("4. При восстановлении всех узлов:")
    print("   - Кластер полностью восстанавливается")
    print("   - Согласованность данных сохраняется")

if __name__ == "__main__":
    main()
