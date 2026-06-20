from firebase_admin import auth

def verify_firebase_token(id_token):
	try:
		decoded_token = auth.verify_id_token(id_token)
		uid = decoded_token["uid"]
		print("User ID: ", uid)
		user =  auth.get_user(uid)
		return user
	except Exception as e:
		print("Error verifying Firebase token: ", e)
		return None