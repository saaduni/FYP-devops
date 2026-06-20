import uuid
from datetime import datetime
from typing import Optional

class FirestoreLogStreamer:
    """Streams live deployment logs and AI agent reasoning directly to Firestore."""
    
    @staticmethod
    def log(
        deployment_id: str,
        stage: str,
        message: str,
        component_id: str = "",
        level: str = "info",
    ) -> None:
        # Always print to console
        print(f"[{level.upper()}] {stage}: {message}")
        
        if not deployment_id:
            return
            
        try:
            from core.database.firebase import initialize_store
            db = initialize_store()
            log_id = str(uuid.uuid4())
            db.collection("deployments").document(deployment_id).collection(
                "logs"
            ).document(log_id).set(
                {
                    "id": log_id,
                    "deployment_id": deployment_id,
                    "component_id": component_id,
                    "stage": stage,
                    "level": level,
                    "message": message,
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )
        except Exception as e:
            print(f"⚠ Failed to write deployment log to Firestore: {e}")
