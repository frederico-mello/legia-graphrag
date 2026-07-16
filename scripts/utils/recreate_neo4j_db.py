#!/usr/bin/env python3
"""Helper para diagnosticar e tentar criar o database neo4j padrao."""
from __future__ import annotations

import os
import sys
import time

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
USER = os.getenv("NEO4J_USER", "neo4j")
PWD = os.getenv("NEO4J_PASSWORD") or sys.exit("NEO4J_PASSWORD ausente")


def main() -> None:
    driver = GraphDatabase.driver(URI, auth=(USER, PWD))
    try:
        with driver.session(database="system") as s:
            print("=== SHOW DATABASES (antes) ===")
            for r in s.run("SHOW DATABASES").data():
                print(f"  {r['name']:<10} status={r['currentStatus']:<10} "
                      f"msg={r['statusMessage'][:60]}")

            print("\n=== Tentando forcar criacao do neo4j ===")
            for cmd in [
                "STOP DATABASE neo4j",
                "DROP DATABASE neo4j IF EXISTS",
                "CREATE DATABASE neo4j IF NOT EXISTS",
            ]:
                print(f">>> {cmd}")
                try:
                    s.run(cmd).consume()
                    print("   OK")
                except Exception as e:
                    print(f"   ERRO: {str(e)[:200]}")
                time.sleep(3)

            print("\n=== SHOW DATABASES (depois) + espera 10s ===")
            time.sleep(10)
            for r in s.run("SHOW DATABASES").data():
                print(f"  {r['name']:<10} status={r['currentStatus']:<10} "
                      f"msg={r['statusMessage'][:60]}")
    finally:
        driver.close()


if __name__ == "__main__":
    main()
