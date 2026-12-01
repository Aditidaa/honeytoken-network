"""Start the Self-Mutating Honeytoken Network dashboard:  python run.py  (http://localhost:8000)"""
import os

from htn import config
from htn.web import create_app

if __name__ == "__main__":
    app = create_app()
    port = int(os.environ.get("PORT", "8000"))
    print(f"\n  Dashboard : http://localhost:{port}")
    print("  First time: open the page and choose 'Create account' to make your own login.\n")
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, threaded=True, debug=False)
