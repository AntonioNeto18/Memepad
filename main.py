import sys

try:
    from memepad.gui import main
except ImportError as exc:
    print(f"Dependência faltando: {exc.name}")
    print("Instale com:  pip install -r requirements.txt")
    sys.exit(1)

if __name__ == "__main__":
    main()
