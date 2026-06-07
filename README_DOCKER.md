# PQC-Aware PoW Gateway - Docker Setup

This Docker environment provides a complete, isolated setup for the PQC-Aware PoW Gateway project, including `liboqs`, `oqs-provider`, and all Python dependencies.

## 1. Prerequisites
- [Docker](https://docs.docker.com/get-docker/)
- [Docker Compose](https://docs.docker.com/compose/install/)

## 2. Build and Run the Project

### Using Docker Compose (Recommended)

To start the **Gateway** and the **Backend Server**:
```bash
docker-compose up -d
```

To run a **Legitimate Client** test:
```bash
docker-compose run --rm client
```

To run an **Attacker Simulation** (50 req/s):
```bash
docker-compose run --rm attacker
```

To view the **Gateway Logs** and statistics:
```bash
docker-compose logs -f gateway
```

### Manual Docker Commands

If you prefer building and running manually:

1. **Build the image**:
   ```bash
   docker build -t pqc-pow-gateway .
   ```

2. **Run a shell in the container**:
   ```bash
   docker run -it --rm pqc-pow-gateway bash
   ```

## 3. Project Structure in Container

- `/app/`: Project files (`gateway.py`, `attacker.py`, `client.py`, etc.)
- `/usr/local/lib/ossl-modules/`: Location of `oqsprovider.so`
- `/usr/local/include/oqs/`: liboqs headers
- `/usr/local/lib/`: liboqs static libraries

## 4. Verification

To verify that the PQC provider is correctly loaded in the container:
```bash
docker run --rm pqc-pow-gateway openssl list -providers
```

To check for Kyber/ML-KEM support:
```bash
docker run --rm pqc-pow-gateway openssl list -kem-algorithms | grep mlkem
```
