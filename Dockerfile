# Use Ubuntu 22.04 as base image
FROM ubuntu:22.04

# Avoid prompts during installation
ENV DEBIAN_FRONTEND=noninteractive

# 1. Install system dependencies
RUN apt-get update && apt-get install -y \
    cmake \
    ninja-build \
    gcc \
    g++ \
    git \
    libssl-dev \
    python3 \
    python3-pip \
    python3-venv \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 2. Build and Install liboqs
WORKDIR /opt/oqs
RUN git clone --depth 1 https://github.com/open-quantum-safe/liboqs.git \
    && cd liboqs \
    && mkdir build && cd build \
    && cmake -GNinja -DCMAKE_INSTALL_PREFIX=/usr/local .. \
    && ninja && ninja install

# 3. Build and Install oqs-provider
WORKDIR /opt/oqs
RUN git clone --depth 1 https://github.com/open-quantum-safe/oqs-provider.git \
    && cd oqs-provider \
    && mkdir build && cd build \
    && cmake -GNinja -DCMAKE_INSTALL_PREFIX=/usr/local \
       -Dliboqs_DIR=/usr/local/lib/cmake/liboqs .. \
    && ninja && ninja install

# 4. Set OpenSSL environment
# oqs-provider installs into the distro OpenSSL module directory on Ubuntu.
ENV OPENSSL_MODULES=/usr/lib/x86_64-linux-gnu/ossl-modules

# 5. Setup project directory
WORKDIR /app
COPY . /app/

# 6. Install Python dependencies
RUN pip3 install --no-cache-dir -r requirements.txt

# 7. Generate a broadly compatible server certificate.
# Keep PQC group negotiation in the TLS handshake, but use RSA here because
# the stock OpenSSL s_server in this image rejects ML-DSA certificates.
RUN openssl req -x509 -new -newkey rsa:2048 \
    -keyout server.key -out server.crt \
    -nodes -days 365 \
    -subj "/CN=pqc-test-server" \
    -provider oqsprovider -provider default

# Default command: show providers
CMD ["openssl", "list", "-providers"]
