#!/usr/bin/env python3
"""
Простой клиент для тестирования RAFT key-value хранилища
"""
import requests
import time
import json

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

def get_value(node_url, key):
    """Получить значение по ключу"""
    try:
        response = requests.get(f"{node_url}/get/{key}", timeout=2)
        return response.json()
    except Exception as e:
        return {"error": str(e)}

def print_cluster_status(nodes):
    """Вывести статус всех узлов"""
    print("\n=== Статус кластера ===")
    for node in nodes:
        status = get_status(node)
        if "error" not in status:
            print(f"{node}: состояние={status['state']}, срок={status['current_term']}, "
                  f"лидер={status['leader']}, длина лога={status['log_length']}, "
                  f"кол-во записей={len(status['kv'])}")
        else:
            print(f"{node}: {status['error']}")
    print()

def find_leader(nodes):
    """Найти лидера"""
    for node in nodes:
        status = get_status(node)
        if "error" not in status and status['state'] == 'leader':
            return node, status
    return None, None

def wait_for_leader(nodes, timeout=10):
    """Дождаться выбора лидера"""
    start_time = time.time()
    while time.time() - start_time < timeout:
        leader, status = find_leader(nodes)
        if leader:
            return leader, status
        time.sleep(0.5)
    return None, None

def main():
    nodes = [
        "http://localhost:8000",
        "http://localhost:8001",
        "http://localhost:8002"
    ]

    print("Клиент для тестирования RAFT Key-Value хранилища")
    print("================================================")

    # Проверка статуса кластера
    print("\n[ШАГ 1] Статус кластера")
    print_cluster_status(nodes)

    # Ожидание лидера
    print("[ШАГ 2] Ожидание выбора лидера...")
    leader, leader_status = wait_for_leader(nodes)
    if leader:
        print(f"✓ Лидер найден: {leader} (ID узла: {leader_status['node_id']}, срок: {leader_status['current_term']})")
    else:
        print("✗ Лидер не найден! Кластер может быть не готов.")
        return

    # Тест основных операций
    print("\n[ШАГ 3] Тест основных операций")

    # Запись данных
    test_data = {
        "key1": "value1",
        "key2": "value2",
        "key3": "value3"
    }

    print("\n[ШАГ 3a] Запись данных через лидера:")
    for key, value in test_data.items():
        result = set_value(leader, key, value)
        print(f"  SET {key}={value}: {result.get('result', 'ОШИБКА')}")
        time.sleep(0.5)

    # Проверка репликации
    print("\n[ШАГ 3b] Проверка репликации на всех узлах...")
    time.sleep(1)
    for node in nodes:
        status = get_status(node)
        if "error" not in status:
            print(f"  {node}: kv={status['kv']}")

    # Получение данных с разных узлов
    print("\n[ШАГ 3c] Чтение данных с разных узлов (GET)")
    for key in test_data.keys():
        for node in nodes:
            result = get_value(node, key)
            value = result.get('value', 'ОШИБКА')
            print(f"  GET {key} с {node}: {value}")

    print("\n[ШАГ 4] Тест завершён")
    print_cluster_status(nodes)

if __name__ == "__main__":
    main()
