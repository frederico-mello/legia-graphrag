"""Script direto para rodar semantic (chama src/semantic/cli.py)."""
import sys
sys.path.insert(0, r"C:\Users\Frederico\workspace\legia-graphrag")

from src.semantic.cli import main

if __name__ == "__main__":
    sys.argv = ["semantic", "--skip-similar-to"]
    main()
