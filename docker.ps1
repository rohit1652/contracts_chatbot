# Docker Helper Script for Windows PowerShell

param(
    [Parameter(Mandatory=$false)]
    [ValidateSet("build", "up", "down", "restart", "logs", "status", "clean", "ps", "exec", "migrate", "prod-up", "prod-down")]
    [string]$Command,

    [Parameter(Mandatory=$false)]
    [string]$Service,

    [Parameter(Mandatory=$false)]
    [switch]$Follow
)

Write-Host "Contracts Chatbot Docker Helper" -ForegroundColor Cyan
Write-Host "================================" -ForegroundColor Cyan
Write-Host ""

function Show-Usage {
    Write-Host "Usage: .\docker.ps1 [Command] [Options]" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Commands:" -ForegroundColor Yellow
    Write-Host "  build       - Build the Docker image" -ForegroundColor White
    Write-Host "  up          - Start all services (dev)" -ForegroundColor White
    Write-Host "  down        - Stop all services" -ForegroundColor White
    Write-Host "  restart     - Restart all services" -ForegroundColor White
    Write-Host "  logs        - Show logs from services" -ForegroundColor White
    Write-Host "  status      - Show status of containers" -ForegroundColor White
    Write-Host "  clean       - Remove all containers, volumes, and images" -ForegroundColor White
    Write-Host "  ps          - List running containers" -ForegroundColor White
    Write-Host "  exec        - Execute command in a container" -ForegroundColor White
    Write-Host "  migrate     - Run database migrations" -ForegroundColor White
    Write-Host "  prod-up     - Start production services" -ForegroundColor White
    Write-Host "  prod-down   - Stop production services" -ForegroundColor White
    Write-Host ""
    Write-Host "Options:" -ForegroundColor Yellow
    Write-Host "  -Service    - Specify service name (app, postgres)" -ForegroundColor White
    Write-Host "  -Follow     - Follow log output (for logs command)" -ForegroundColor White
    Write-Host ""
    Write-Host "Examples:" -ForegroundColor Yellow
    Write-Host "  .\docker.ps1 build" -ForegroundColor White
    Write-Host "  .\docker.ps1 up" -ForegroundColor White
    Write-Host "  .\docker.ps1 logs -Service app -Follow" -ForegroundColor White
    Write-Host "  .\docker.ps1 exec -Service app bash" -ForegroundColor White
}

switch ($Command) {
    "build" {
        Write-Host "Building Docker image..." -ForegroundColor Green
        docker build -t contracts-chatbot:latest .
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Build successful!" -ForegroundColor Green
        } else {
            Write-Host "Build failed!" -ForegroundColor Red
            exit 1
        }
    }

    "up" {
        Write-Host "Starting services (dev mode)..." -ForegroundColor Green
        docker-compose up -d
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Services started!" -ForegroundColor Green
            Write-Host "Access the app at: http://localhost:8501" -ForegroundColor Cyan
        }
    }

    "down" {
        Write-Host "Stopping services..." -ForegroundColor Yellow
        docker-compose down
        Write-Host "Services stopped." -ForegroundColor Green
    }

    "restart" {
        Write-Host "Restarting services..." -ForegroundColor Yellow
        docker-compose restart
        Write-Host "Services restarted." -ForegroundColor Green
    }

    "logs" {
        $svc = if ($Service) { $Service } else { "" }
        if ($Follow) {
            Write-Host "Showing logs (following output)..." -ForegroundColor Green
            docker-compose logs -f $svc
        } else {
            Write-Host "Showing logs..." -ForegroundColor Green
            docker-compose logs --tail=100 $svc
        }
    }

    "status" {
        Write-Host "Container status:" -ForegroundColor Green
        docker-compose ps
    }

    "clean" {
        Write-Host "This will remove all containers, volumes, and images!" -ForegroundColor Red
        $confirm = Read-Host "Are you sure? (yes/no)"
        if ($confirm -eq "yes") {
            Write-Host "Cleaning up..." -ForegroundColor Yellow
            docker-compose down -v
            docker rmi contracts-chatbot:latest -ErrorAction SilentlyContinue
            Write-Host "Cleanup complete." -ForegroundColor Green
        } else {
            Write-Host "Cleanup cancelled." -ForegroundColor Yellow
        }
    }

    "ps" {
        Write-Host "Running containers:" -ForegroundColor Green
        docker ps --filter "name=contracts_chatbot"
    }

    "exec" {
        if (-not $Service) {
            Write-Host "Error: Please specify a service with -Service" -ForegroundColor Red
            exit 1
        }
        Write-Host "Executing in $Service..." -ForegroundColor Green
        docker-compose exec $Service bash
    }

    "migrate" {
        Write-Host "Running database migrations..." -ForegroundColor Green
        docker-compose exec app python -m src.db.migrations migrate
    }

    "prod-up" {
        Write-Host "Starting production services..." -ForegroundColor Green
        docker-compose -f docker-compose.prod.yml up -d
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Production services started!" -ForegroundColor Green
            Write-Host "Access the app at: http://localhost:8501" -ForegroundColor Cyan
        }
    }

    "prod-down" {
        Write-Host "Stopping production services..." -ForegroundColor Yellow
        docker-compose -f docker-compose.prod.yml down
        Write-Host "Production services stopped." -ForegroundColor Green
    }

    default {
        Show-Usage
    }
}
