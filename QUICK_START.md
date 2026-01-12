# Краткая справка по проекту

## Структура проекта

```
key-value-1/
├── node.py                          # Реализация узла RAFT
├── Dockerfile                       # Docker образ
├── docker-compose.yml               # Конфигурация кластера (3 узла)
├── requirements.txt                 # Зависимости Python
├── Makefile                         # Команды для управления
├── README.md                        # Полная документация
├── EXPERIMENTS_RESULTS.md           # Результаты экспериментов
├── QUICK_START.md                   # Этот файл
├── test_client.py                   # Клиент для тестирования
├── experiment1_leader_failure.py    # Эксперимент 1: Отказ лидера
├── experiment2_quorum_loss.py       # Эксперимент 2: Потеря кворума
└── experiment3_pause_resume.py      # Эксперимент 3: Пауза/возобновление
```

## Быстрый старт

### 1. Сборка и запуск

```bash
# Сборка Docker образов
make build

# Запуск кластера
make up

# Проверка статуса
make status
```

### 2. Базовое тестирование

```bash
# Запуск тестового клиента
make test

# Или напрямую
python3 test_client.py
```

### 3. Проведение экспериментов

```bash
# Эксперимент 1: Отказ лидера
make exp1

# Эксперимент 2: Потеря кворума
make exp2

# Эксперимент 3: Пауза и восстановление
make exp3

# Все эксперименты последовательно
make all-exps
```

### 4. Остановка и очистка

```bash
# Остановка кластера
make down

# Полная очистка (удаление volumes)
make clean

# Перезапуск
make restart
```

## Основные команды Makefile

| Команда | Описание |
|---------|----------|
| `make help` | Показать справку |
| `make build` | Собрать Docker образы |
| `make up` | Запустить кластер |
| `make down` | Остановить кластер |
| `make restart` | Перезапустить кластер |
| `make clean` | Удалить все контейнеры и volumes |
| `make logs` | Показать логи всех узлов |
| `make status` | Проверить статус кластера |
| `make test` | Запустить базовый тест |
| `make exp1` | Эксперимент 1 |
| `make exp2` | Эксперимент 2 |
| `make exp3` | Эксперимент 3 |

## API Эндпоинты

### Установка значения (только на лидере)

```bash
curl -X POST http://localhost:8000/set \
  -H "Content-Type: application/json" \
  -d '{"key": "mykey", "value": "myvalue"}'
```

**Ответ**:
```json
{
  "result": "ok",
  "commit_index": 5
}
```

### Получение значения

```bash
curl http://localhost:8000/get/mykey
```

**Ответ**:
```json
{
  "value": "myvalue",
  "node_id": "n1",
  "state": "leader",
  "leader": "n1"
}
```

### Получение статуса узла

```bash
curl http://localhost:8000/status
```

**Ответ**:
```json
{
  "node_id": "n1",
  "state": "leader",
  "current_term": 3,
  "leader": "n1",
  "commit_index": 5,
  "last_applied": 5,
  "log_length": 6,
  "peers": ["n2:8001", "n3:8002"],
  "kv": {"key1": "value1"}
}
```

## Порты узлов

| Узел | Порт | URL |
|------|------|-----|
| n1 | 8000 | http://localhost:8000 |
| n2 | 8001 | http://localhost:8001 |
| n3 | 8002 | http://localhost:8002 |

## Полезные Docker команды

```bash
# Логи конкретного узла
docker logs raft_n1
docker logs raft_n2
docker logs raft_n3

# Остановить конкретный узел
docker stop raft_n1

# Запустить остановленный узел
docker start raft_n1

# Пауза контейнера
docker pause raft_n1

# Возобновить контейнер
docker unpause raft_n1

# Войти в контейнер для отладки
docker exec -it raft_n1 bash

# Проверить состояние контейнеров
docker ps -a

# Удалить все данные
docker-compose down -v
```

## Эксперименты

### Эксперимент 1: Отказ лидера

**Что тестирует**: Перевыбор лидера при отказе текущего лидера

**Ожидаемый результат**:
- Кластер выбирает нового лидера через 3-5 секунд
- Данные остаются доступными
- Восстановившийся узел rejoind как follower

**Запуск**:
```bash
python3 experiment1_leader_failure.py
```

### Эксперимент 2: Потеря кворума

**Что тестирует**: Поведение системы при потере и восстановлении кворума

**Ожидаемый результат**:
- С 2/3 узлов: записи работают
- С 1/3 узла: записи блокируются
- При восстановлении: работа возобновляется

**Запуск**:
```bash
python3 experiment2_quorum_loss.py
```

### Эксперимент 3: Пауза и восстановление

**Что тестирует**: Временные сетевые разделения

**Ожидаемый результат**:
- При паузе лидера: выбор нового лидера
- При восстановлении: синхронизация
- Данные консистентны

**Запуск**:
```bash
python3 experiment3_pause_resume.py
```

## Результаты экспериментов

Полные результаты экспериментов с графиками и анализом доступны в файле:
**`EXPERIMENTS_RESULTS.md`**

## Архитектура RAFT

### Состояния узла
- **Follower**: Пассивное состояние
- **Candidate**: Кандидат на выборах
- **Leader**: Активное состояние, обрабатывает запросы

### Персистентность
Каждый узел сохраняет на диск:
- `current_term`: Текущий терм
- `voted_for`: За кого голосовал
- `log`: Лог команд
- `commit_index`: Индекс последней зафиксированной записи
- `kv`: Состояние Key-Value хранилища

### Кворум
Для кластера из 3 узлов кворум = 2 узла
- Запись возможна только при кворуме
- Это предотвращает split-brain ситуации

## Troubleshooting

### Проблема: Кластер не запускается

**Решение**:
```bash
# Проверить логи
make logs

# Очистить и перезапустить
make clean
make build
make up
```

### Проблема: Нет лидера

**Решение**:
```bash
# Подождать 5-10 секунд
make status

# Проверить логи
docker logs raft_n1
docker logs raft_n2
docker logs raft_n3
```

### Проблема: Эксперименты не работают

**Решение**:
```bash
# Убедиться, что кластер запущен
make status

# Перезапустить
make restart
```

## Технические детали

- **Язык**: Python 3.11
- **Фреймворк**: FastAPI
- **Контейнеризация**: Docker + Docker Compose
- **Алгоритм**: RAFT (Leader Election + Log Replication)
- **Персистентность**: JSON файлы в Docker volumes
- **Сеть**: Docker bridge network

## Дополнительные ресурсы

- [RAFT Paper](https://raft.github.io/raft.pdf)
- [RAFT Visualization](https://raft.github.io/)
- [The Log: What every software engineer should know about real-time data's unifying abstraction](https://engineering.linkedin.com/distributed-systems/log-what-every-software-engineer-should-know-about-real-time-datas-unifying-abstraction)

## Контакты

Проект разработан для учебных целей по распределенным системам.

**Дата**: 11 января 2026
**Автор**: Даня Комаров
