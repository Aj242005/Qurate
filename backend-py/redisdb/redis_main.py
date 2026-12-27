import redis
import os
import time
import json
import hmac
from models import userModel, falseRes, trueRes

class RedisBasic:
    def __init__(self, host=None, database=None):
        url = os.getenv("REDIS_URL") or os.getenv("KV_URL")
        if not host and url:
            if os.getenv("ENVIRONMENT") == "production" and not url.startswith("rediss://"):
                raise RuntimeError("Hosted Redis must use TLS")
            self.redisClient = redis.Redis.from_url(
                url, decode_responses=True, socket_connect_timeout=5, socket_timeout=8,
            )
            return
        if not host and os.getenv("SESSION_STORE") == "auto" and not os.getenv("REDIS_HOST"):
            if os.getenv("DODO_ENVIRONMENT", "disabled") != "disabled":
                raise RuntimeError("Redis is required before enabling billing")
            from redisdb.atlas_cache import AtlasCache
            self.redisClient = AtlasCache(database)
            return
        host = host or os.getenv("REDIS_HOST", "localhost")
        port = int(os.getenv("REDIS_PORT", "6379"))
        self.redisClient = redis.Redis(host=host, port=port, decode_responses=True)

    def getSchemaContext(self, dbname: str) -> str | None:
        return self.redisClient.get(f"schema:{dbname}")

    def setSchemaContext(self, dbname: str, context: str, ttl: int = 300) -> None:
        self.redisClient.set(f"schema:{dbname}", context, ex=ttl)

    def invalidateSchemaContext(self, dbname: str) -> None:
        self.redisClient.delete(f"schema:{dbname}")

    def isDatabaseRoleReady(self, dbname: str) -> bool:
        return self.redisClient.exists(f"db-role-ready:{dbname}") > 0

    def markDatabaseRoleReady(self, dbname: str, ttl: int = 300) -> None:
        self.redisClient.set(f"db-role-ready:{dbname}", "1", ex=ttl)

    def storePendingOperation(self, token: str, operation: dict) -> bool:
        return bool(self.redisClient.set(
            f"pending-operation:{token}", json.dumps(operation), ex=300, nx=True
        ))

    def consumePendingOperation(self, token: str) -> dict | None:
        value = self.redisClient.getdel(f"pending-operation:{token}")
        return json.loads(value) if value else None

    def getPendingOperation(self, token: str) -> dict | None:
        value = self.redisClient.get(f"pending-operation:{token}")
        return json.loads(value) if value else None

    def storeOperationCode(self, token: str, digest: str) -> None:
        self.redisClient.set(f"operation-code:{token}", digest, ex=300)
        self.redisClient.delete(f"operation-code-attempts:{token}")

    def verifyOperationCode(self, token: str, digest: str) -> bool:
        key = f"operation-code:{token}"
        expected = self.redisClient.get(key)
        if not expected:
            return False
        attempts = self.redisClient.incr(f"operation-code-attempts:{token}")
        self.redisClient.expire(f"operation-code-attempts:{token}", 300)
        if attempts > 5:
            self.redisClient.delete(key)
            return False
        if not hmac.compare_digest(expected, digest):
            return False
        return bool(self.redisClient.getdel(key))
    
    def addRefreshTokenToRedis(self, refreshToken: str, email: str) -> falseRes.ErrRes | trueRes.SuccessRes:
        try:
            response = self.redisClient.hset(f'refresh:{email}', mapping={refreshToken: "True"})
            self.redisClient.expire(f'refresh:{email}', 604800)
            return trueRes.SuccessRes(
                status=201,
                message="New refresh token is added to the redis client",
                anotherValid=response
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=511,
                message="Error adding refresh token to the redis client",
                anotherValid=e
            )

    def invalidateRefreshToken(self, refreshToken: str, email: str) -> falseRes.ErrRes | trueRes.SuccessRes:
        try:
            # Store the current timestamp as string to allow a grace period for concurrent rotation requests
            now_str = str(time.time())
            response = self.redisClient.hset(f'refresh:{email}', mapping={refreshToken: now_str})
            self.redisClient.expire(f'refresh:{email}', 604800)
            return trueRes.SuccessRes(
                status=201,
                message="Invalidated a refresh token",
                anotherValid=response
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=511,
                message="Error invalidating refresh token",
                anotherValid=e
            )

    def checkRefreshTokenStatus(self, refreshToken: str, email: str) -> falseRes.ErrRes | trueRes.SuccessRes:
        try:
            response = self.redisClient.hget(f'refresh:{email}', refreshToken)
            is_valid = False
            if response in ("True", "true", "1"):
                is_valid = True
            elif response is not None:
                try:
                    # Valid if invalidated within the 15-second grace period
                    invalidated_at = float(response)
                    is_valid = (time.time() - invalidated_at) < 15.0
                except ValueError:
                    is_valid = False
            
            return trueRes.SuccessRes(
                status=200,
                message="Status of refresh token's validity",
                anotherValid=is_valid
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=511,
                message="Error checking refresh token's status",
                anotherValid=e
            )

    def addUserDataToRedis(self, user: userModel.User) -> falseRes.ErrRes | trueRes.SuccessRes:
        try:
            safe_mapping = {k: str(v) for k, v in user.model_dump().items() if v is not None}
            response = self.redisClient.hset(f'user:{user.email}', mapping=safe_mapping)
            self.redisClient.expire(f'user:{user.email}', time=1800)
            return trueRes.SuccessRes(
                status=201,
                message="successfully added the user to redis",
                anotherValid=response
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=511,
                message="Error adding user data to the redis Client",
                anotherValid=e 
            )

    def getUserDetailsFromRedis(self, email: str) -> falseRes.ErrRes | trueRes.SuccessRes:
        try:
            response = self.redisClient.hgetall(f'user:{email}')
            return trueRes.SuccessRes(
                status=200,
                message="successfully retrieved the user data from redis",
                anotherValid=response,
            )
        except Exception as e:
            return falseRes.ErrRes(
                status=512,
                message="Error retrieving user data from the redis Client",
                anotherValid=e 
            )
