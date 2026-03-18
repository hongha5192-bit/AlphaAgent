#!/usr/bin/env python3
"""
API Server Startup Script
"""
import os
import sys
import uvicorn

if __name__ == "__main__":
    print("="*60)
    print("Starting Quantitative Backtest API Server")
    print("="*60)
    print("Service Address: http://localhost:8001")
    print("API Documentation: http://localhost:8001/docs")
    print("Health Check: http://localhost:8001/health")
    print("Example Parameters: http://localhost:8001/example")
    print("Expression Test (POST): http://localhost:8001/test_expr")
    print("="*60)
    
    # Start server
    uvicorn.run(
        "api_server_fast:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    ) 