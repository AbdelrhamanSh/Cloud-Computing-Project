# Cloud Management System
## User Manual

**Course:** Cloud Computing and Networking

**Project:** Cloud Management System

**Document:** User Manual

**Version:** 1.0 â€” Draft

---

## Table of Contents

1. Introduction
2. System Requirements
3. Installation
4. Running the Application
5. Main Menu
6. Create Virtual Machine
7. Create Dockerfile
8. Build Docker Image
9. List Docker Images
10. List Running Containers
11. Stop Container
12. Search Local Images
13. Search DockerHub
14. Pull Docker Image
15. Common Errors and Troubleshooting

---

## 1. Introduction

The Cloud Management System is a Python-based application designed
to simplify the management of virtual machines, Docker images,
and containers through an interactive command-line interface.

The application allows users to perform common cloud computing
and virtualization tasks without memorizing complex terminal
commands.

The system integrates QEMU for virtual machine management and
Docker for image and container management.

### Main Features

- Create virtual machines using QEMU.
- Generate Dockerfiles.
- Build Docker images.
- Display local Docker images.
- Manage running containers.
- Search for local and remote Docker images.
- Download images from DockerHub.

---

## 2. System Requirements

The complete system requires the following software.

| Software | Purpose |
|----------|---------|
| Python 3.10 or later | Run the application |
| Docker Desktop or Docker Engine | Manage images and containers |
| QEMU | Create and run virtual machines |
| Git | Download and manage project source code |

An internet connection is required for online searches,
downloading Docker images, and retrieving missing base images.

---

## 3. Installation

Detailed installation instructions will be provided by
the project integration team.

---

## 4. Running the Application

Application startup instructions will be added after
the main menu integration is completed.

---

## 5. Main Menu

The application provides the following menu options.

| Option | Operation |
|--------|-----------|
| 1 | Create Virtual Machine |
| 2 | Create Dockerfile |
| 3 | Build Docker Image |
| 4 | List Docker Images |
| 5 | List Running Containers |
| 6 | Stop Container |
| 7 | Search Local Images |
| 8 | Search DockerHub |
| 9 | Pull Docker Image |
| 0 | Exit |

---

## 6. Create Virtual Machine

Documentation pending completion of the QEMU module.

---

## 7. Create Dockerfile

### Description

This feature allows users to create a Dockerfile by entering
a target directory and a set of Dockerfile instructions.

The application automatically creates missing directories,
validates the content, and requests confirmation before
overwriting an existing Dockerfile.

### How to Use

1. Select option 2 from the main menu.
2. Enter the target directory.
3. Confirm overwriting if a Dockerfile already exists.
4. Enter the Dockerfile instructions line by line.
5. Type END on a separate line to finish.
6. Wait for the confirmation message.

During standalone testing, run the following command
from the project root directory.

```bash
python modules/dockerfile_manager.py
```

### Example Target Directory

```text
examples/sample_app
```

### Example Dockerfile Input

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY app.py .
CMD ["python", "app.py"]
```

After entering the instructions, type the following
on a separate line.

```text
END
```

The END keyword terminates the input process and is
excluded from the saved Dockerfile.

### Expected Output

```text
Dockerfile created successfully!
Location: examples\sample_app\Dockerfile
```

### Validation and Error Handling

| Scenario | System Response |
|----------|----------------|
| Empty directory input | Error: Directory cannot be empty. |
| Empty Dockerfile content | Error: Dockerfile cannot be empty. |
| Existing Dockerfile | Requests overwrite confirmation |
| Overwrite rejected | Operation cancelled. |
| Missing target directory | Creates the required directories |
| File system error | Displays an error message |

---

## 8. Build Docker Image

### Description

This feature allows users to build a Docker image from
an existing Dockerfile.

The application validates the Dockerfile path, image name,
and tag before executing the Docker build command.

### Prerequisites

- Docker must be installed and running.
- A valid Dockerfile must exist.
- All required application files must be available
  in the build context.
- Internet access may be required to download base images.

### How to Use

1. Select option 3 from the main menu.
2. Enter the Dockerfile path.
3. Enter a valid lowercase image name.
4. Enter an image tag.
5. Wait for the build process to finish.
6. Check the displayed build result.

During standalone testing, run the following command
from the project root directory.

```bash
python modules/image_builder.py
```

### Example Input

| Parameter | Example Value |
|-----------|---------------|
| Dockerfile Path | examples/sample_app/Dockerfile |
| Image Name | demo |
| Image Tag | v1 |

### Example Execution

```text
===== Build Docker Image =====

Enter Dockerfile path: examples/sample_app/Dockerfile
Enter image name: demo
Enter image tag: v1

Building Docker Image: demo:v1
```

The application executes a Docker build command equivalent
to the following.

```bash
docker build -t demo:v1 -f examples/sample_app/Dockerfile examples/sample_app
```

### Expected Output

```text
Docker Image built successfully!
Image Name: demo:v1
```

### Verify the Created Image

Users can verify that the image exists locally by running:

```bash
docker images demo
```

The image named demo with the tag v1 should appear
in the local image list.

### Run the Sample Application

The created image can be tested using the following command.

```bash
docker run --rm demo:v1
```

### Expected Application Output

```text
================================
Welcome to Cloud Management System
Docker is working successfully!
================================
```

### Validation and Error Handling

| Scenario | System Response |
|----------|----------------|
| Invalid Dockerfile path | Error: Dockerfile not found. |
| Uppercase image name | Displays an invalid image name error |
| Invalid image tag | Error: Invalid image tag. |
| Docker executable unavailable | Displays a Docker installation error |
| Docker build failure | Displays build errors and a failure message |

---

## 9. List Docker Images

Documentation pending completion of the container management module.

---

## 10. List Running Containers

Documentation pending completion of the container management module.

---

## 11. Stop Container

Documentation pending completion of the container management module.

---

## 12. Search Local Images

Documentation pending completion of the image search module.

---

## 13. Search DockerHub

Documentation pending completion of the DockerHub module.

---

## 14. Pull Docker Image

Documentation pending completion of the DockerHub module.

---

## 15. Common Errors and Troubleshooting

Additional troubleshooting instructions will be provided
by the container management team.

---
