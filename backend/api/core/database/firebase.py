import firebase_admin
from firebase_admin import credentials, firestore
import os

def initialize_app():
	# Use absolute path for service account
	try:
		# Check if Firebase is already initialized
		firebase_admin.get_app()
		print("Firebase app already initialized")
	except ValueError:
		# App doesn't exist, initialize it
		try:
			print("Initializing Firebase app")
			service_account_path = os.path.join(os.path.dirname(__file__), "service_account.json")
			cred = credentials.Certificate(service_account_path)
			firebase_admin.initialize_app(cred)
			print("Firebase app initialized successfully")
		except Exception as e:
			print("Error initializing Firebase app:", e)
			raise e
	
def initialize_store():
	db = firestore.client()
	return db


def warm_firestore():
    """Pre-warm the Firestore gRPC channel so the first real request
    doesn't pay the cold-start penalty."""
    try:
        db = initialize_store()
        # Lightweight read that forces the gRPC channel to connect
        list(db.collection("users").limit(1).stream())
        print("✓ Firestore channel warmed")
    except Exception as e:
        print(f"⚠ Firestore warm-up failed (non-fatal): {e}")