from backend.security.password_utils import pwd_context
print(pwd_context.hash("testpassword123"))
