.PHONY: help build up down restart clean test exp1 exp2 exp3

help:
	@echo "RAFT Key-Value Store - Available Commands:"
	@echo ""
	@echo "  make build        - Build Docker images"
	@echo "  make up           - Start the cluster"
	@echo "  make down         - Stop the cluster"
	@echo "  make restart      - Restart the cluster"
	@echo "  make clean        - Remove all containers and volumes"
	@echo "  make logs         - Show logs from all nodes"
	@echo "  make status       - Check cluster status"
	@echo "  make test         - Run basic functionality test"
	@echo "  make exp1         - Run Experiment 1: Leader Failure"
	@echo "  make exp2         - Run Experiment 2: Quorum Loss"
	@echo "  make exp3         - Run Experiment 3: Pause/Resume"
	@echo "  make all-exps     - Run all experiments sequentially"
	@echo ""

build:
	@echo "Building Docker images..."
	docker-compose build

up:
	@echo "Starting RAFT cluster..."
	docker-compose up -d
	@echo "Waiting for nodes to start..."
	@sleep 5
	@echo "Cluster started!"
	@make status

down:
	@echo "Stopping RAFT cluster..."
	docker-compose down
	@echo "Cluster stopped."

restart:
	@echo "Restarting cluster..."
	@make down
	@make up

clean:
	@echo "Removing all containers and volumes..."
	docker-compose down -v
	@echo "Cleanup complete."

logs:
	docker-compose logs -f

status:
	@echo "Checking cluster status..."
	@python3 test_client.py

test:
	@echo "Running basic functionality test..."
	@python3 test_client.py

exp1:
	@echo "Running Experiment 1: Leader Failure and Re-election"
	@python3 experiment1_leader_failure.py

exp2:
	@echo "Running Experiment 2: Quorum Loss and Recovery"
	@python3 experiment2_quorum_loss.py

exp3:
	@echo "Running Experiment 3: Pause and Resume Containers"
	@python3 experiment3_pause_resume.py

all-exps:
	@echo "Running all experiments..."
	@echo ""
	@make exp1
	@echo ""
	@sleep 3
	@make exp2
	@echo ""
	@sleep 3
	@make exp3
