from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from models import userModel
import datetime
import hashlib
import re
import os


class MongoDB:
    def __init__(self, uri: str):
        self.mongoclient = MongoClient(uri)
        self.database = self.mongoclient[os.getenv("MONGO_DB_NAME") or "main-db"]
        self.collection = self.database["user"]
        self.collection.create_index("email", unique=True)
        self.chat_collection = self.database["chat_history"]
        self.chat_collection.create_index("scope", sparse=True)
        self.chat_collection.create_index("user_id")
        self.schema_vector_collection = self.database["schema_vectors"]
        self.conversation_vector_collection = self.database["conversation_vectors"]
        self.procedure_proposal_collection = self.database["procedure_proposals"]
        self.approved_procedure_collection = self.database["approved_procedures"]
        self.workspace_collection = self.database["workspaces"]
        self.invitation_collection = self.database["workspace_invitations"]
        self.dashboard_collection = self.database["dashboards"]
        self.dashboard_collection.create_index([("user_id", 1), ("database", 1), ("created_at", -1)])
        self.workspace_collection.create_index("workspace_id", unique=True)
        self.invitation_collection.create_index("token_sha256", unique=True)
        self.invitation_collection.create_index("expires_at", expireAfterSeconds=0)

    def createWorkspace(self, workspace_id: str, name: str, dbname: str, user_id: str, email: str) -> dict:
        workspace = {
            "workspace_id": workspace_id,
            "name": name,
            "database": dbname,
            "owner_user_id": user_id,
            "members": [{"user_id": user_id, "email": email, "role": "owner", "access": {}}],
            "created_at": datetime.datetime.now(datetime.timezone.utc),
        }
        self.workspace_collection.insert_one(workspace)
        workspace.pop("_id", None)
        return workspace

    def getWorkspace(self, workspace_id: str) -> dict | None:
        return self.workspace_collection.find_one({"workspace_id": workspace_id}, {"_id": 0})

    def saveDashboard(self, user_id: str, database: str, title: str, sql: str, presentation: str) -> dict:
        dashboard = {"dashboard_id": hashlib.sha256(f"{user_id}:{database}:{title}:{sql}".encode()).hexdigest()[:24],
                     "user_id": user_id, "database": database, "title": title[:100],
                     "sql": sql, "presentation": presentation,
                     "created_at": datetime.datetime.now(datetime.timezone.utc)}
        self.dashboard_collection.update_one({"dashboard_id": dashboard["dashboard_id"], "user_id": user_id, "database": database}, {"$set": dashboard}, upsert=True)
        return {key: dashboard[key] for key in ("dashboard_id", "title", "presentation")}

    def listDashboards(self, user_id: str, database: str) -> list[dict]:
        return list(self.dashboard_collection.find({"user_id": user_id, "database": database},
            {"_id": 0, "dashboard_id": 1, "title": 1, "presentation": 1}).sort("created_at", -1).limit(50))

    def getDashboard(self, user_id: str, database: str, dashboard_id: str) -> dict | None:
        return self.dashboard_collection.find_one({"dashboard_id": dashboard_id, "user_id": user_id, "database": database}, {"_id": 0})

    def listWorkspaces(self, user_id: str) -> list[dict]:
        workspaces = list(self.workspace_collection.find(
            {"members.user_id": user_id},
            {"_id": 0, "database": 0},
        ).sort("created_at", 1))
        return [self.workspaceForUser(workspace, user_id) for workspace in workspaces]

    @staticmethod
    def workspaceForUser(workspace: dict, user_id: str) -> dict:
        actor = next(member for member in workspace["members"] if member["user_id"] == user_id)
        actor_access = actor.get("access") or {}
        safe = dict(workspace)
        safe.pop("database", None)
        safe["members"] = []
        for member in workspace["members"]:
            visible = dict(member)
            if actor["role"] == "admin":
                visible["access"] = {
                    table: [column for column in columns if column in actor_access.get(table, [])]
                    for table, columns in (member.get("access") or {}).items()
                    if table in actor_access and any(column in actor_access[table] for column in columns)
                }
            elif actor["role"] != "owner" and member["user_id"] != user_id:
                visible["access"] = {}
            safe["members"].append(visible)
        return safe

    def createWorkspaceInvitation(self, invitation: dict) -> None:
        self.invitation_collection.insert_one(invitation)

    def getWorkspaceInvitation(self, token_sha256: str) -> dict | None:
        return self.invitation_collection.find_one({"token_sha256": token_sha256}, {"_id": 0})

    def addWorkspaceMember(self, workspace_id: str, user_id: str, email: str, role: str) -> bool:
        result = self.workspace_collection.update_one(
            {"workspace_id": workspace_id, "members.user_id": {"$ne": user_id}},
            {"$push": {"members": {"user_id": user_id, "email": email, "role": role, "access": {}}}},
        )
        return result.modified_count == 1

    def removeWorkspaceMember(self, workspace_id: str, user_id: str) -> bool:
        result = self.workspace_collection.update_one(
            {"workspace_id": workspace_id, "owner_user_id": {"$ne": user_id}},
            {"$pull": {"members": {"user_id": user_id}}},
        )
        return result.modified_count == 1

    def setWorkspaceMemberAccess(self, workspace_id: str, user_id: str, access: dict[str, list[str]]) -> bool:
        result = self.workspace_collection.update_one(
            {"workspace_id": workspace_id, "members.user_id": user_id},
            {"$set": {"members.$.access": access}},
        )
        return result.matched_count == 1

    def acceptWorkspaceInvitation(self, token_sha256: str) -> bool:
        result = self.invitation_collection.update_one(
            {"token_sha256": token_sha256, "accepted_at": None},
            {"$set": {"accepted_at": datetime.datetime.now(datetime.timezone.utc)}},
        )
        return result.modified_count == 1

    def addUserInfoToDB(self, userInfo: userModel.User):
        try:
            user_dict = userInfo.model_dump(mode="json")
            response = self.collection.insert_one(user_dict)
            return {
                "status": 201,
                "message": f"User with name : {userInfo.name} have been added to the database",
                "anotherValid": {"inserted_id": str(response.inserted_id)}
            }
        except DuplicateKeyError:
            return {
                "status": 409,
                "message": "An account with this email already exists",
                "anotherValid": None,
            }
        except Exception as e:
            print(f"DB Error: {e}")
            return {
                "status": 501,
                "message": "Internal server error at adding user data to mongo db cloud",
                "anotherValid": str(e)
            }

    def retreieveUserInfo(self, **kwargs):
        try:
            response = self.collection.find_one(kwargs)
            if response:
                response["_id"] = str(response["_id"])
            return {
                "status": 200,
                "message": f"User with details as : {kwargs}'s data have been successfully retrieved",
                "anotherValid": response
            }
        except Exception as e:
            return {
                "status": 502,
                "message": f"Internal server error at retreiving data from the cloud with details as : {kwargs}",
                "anotherValid": str(e)
            }

    def updateUserInfo(self, user_id: str, **toBeupdatedList):
        try:
            update_op = {"$set": toBeupdatedList}
            response = self.collection.update_one({"user_id": user_id}, update_op)
            return {
                "status": 200,
                "message": f"successfully updated the data for user_id : {user_id}",
                "anotherValid": {"modified_count": response.modified_count}
            }
        except Exception as e:
            return {
                "status": 503,
                "message": f"Internal server error at update data onto the cloud for id : {user_id}",
                "anotherValid": str(e)
            }
    def list_chats(self, scope: str) -> list[dict]:
        return list(self.chat_collection.aggregate([
            {"$match": {"$or": [{"scope": scope}, {"user_id": scope}], "history.0": {"$exists": True}}},
            {"$project": {
                "_id": 0, "id": {"$ifNull": ["$chat_id", "legacy"]},
                "title": {"$ifNull": ["$title", "Earlier conversation"]},
                "updated": {"$arrayElemAt": ["$history.timestamp", -1]},
            }},
            {"$sort": {"updated": -1}},
        ]))

    def chat_context(self, user_id: str) -> list[dict]:
        # Keep returned data, SQL and approval tokens out of retrieval.
        docs = self.chat_collection.aggregate([
            {"$match": {"user_id": user_id}},
            {"$project": {"history": {"$filter": {
                "input": "$history", "as": "turn", "cond": {"$eq": ["$$turn.role", "user"]},
            }}}},
            {"$project": {"history.role": 1, "history.timestamp": 1, "history.content": 1, "history.table": 1}},
        ])
        turns = next(docs, {}).get("history", [])
        for turn in turns:
            if turn.get("table"):
                turn["content"] = f"[Table {turn['table']}] {turn['content']}"
        return turns

    def save_turns(self, user_id: str, turns: list[dict]) -> None:
        scope, _, chat_id = user_id.partition("#")
        title = next((turn["content"] for turn in turns if turn["role"] == "user"), "Earlier conversation")
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.chat_collection.update_one(
            {"user_id": user_id},
            {"$setOnInsert": {"scope": scope, "chat_id": chat_id or "legacy",
                              "title": " ".join(title.split())[:80]},
             "$push": {"history": {"$each": [dict(turn, timestamp=now) for turn in turns], "$slice": -200}}},
            upsert=True,
        )

    def record_confirmation(self, user_id: str, token: str, message: str) -> None:
        """Replace a consumed review so reopening the thread cannot offer it again."""
        turn = {"role": "assistant", "content": message,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "response": {"type": "text", "response": message}}
        try:
            self.chat_collection.update_one(
                {"user_id": user_id, "history.response.response.token": token},
                {"$set": {"history.$": turn}},
            )
        except Exception:
            # The transaction is already committed. A history failure must never suggest retrying it.
            import logging
            logging.warning("Could not save the confirmation receipt")

    def getChatHistory(self, user_id: str, limit: int = 20) -> dict:
        """Returns the last `limit` turns for a user."""
        try:
            doc = self.chat_collection.find_one(
                {"user_id": user_id}, {"history": {"$slice": -(limit + 1)}}
            )
            if not doc:
                return {"status": 200, "message": "No history yet", "anotherValid": []}
            history = doc.get("history", [])
            return {
                "status": 200,
                "message": "Chat history retrieved",
                "more": len(history) > limit,
                "anotherValid": history[-limit:]
            }
        except Exception as e:
            return {
                "status": 505,
                "message": "Error retrieving chat history",
                "anotherValid": str(e)
            }

    def purge_workspace_chats(self, scope: str) -> None:
        # Match only this member and workspace, including all previous grant scopes.
        selector = {"user_id": {"$regex": "^" + re.escape(scope) + r"(?:$|[:#])"}}
        self.chat_collection.delete_many(selector)
        self.conversation_vector_collection.delete_many(selector)

    def clearChatHistory(self, user_id: str) -> dict:
        try:
            self.chat_collection.delete_one({"user_id": user_id})
            self.conversation_vector_collection.delete_many({"user_id": user_id})
            return {"status": 200, "message": "Chat history cleared", "anotherValid": None}
        except Exception as e:
            return {"status": 506, "message": "Error clearing chat history", "anotherValid": str(e)}

    def getSchemaVectors(self, dbname: str, fingerprint: str, model: str) -> list[dict]:
        return list(self.schema_vector_collection.find(
            {"database": dbname, "fingerprint": fingerprint, "model": model},
            {"_id": 0},
        ))

    def replaceSchemaVectors(
        self, dbname: str, fingerprint: str, model: str, documents: list[dict]
    ) -> None:
        self.schema_vector_collection.delete_many({"database": dbname})
        if documents:
            self.schema_vector_collection.insert_many([
                {"database": dbname, "fingerprint": fingerprint, "model": model, **document}
                for document in documents
            ])

    def getConversationVectors(self, user_id: str, model: str) -> list[dict]:
        return list(self.conversation_vector_collection.find(
            {"user_id": user_id, "model": model}, {"_id": 0}
        ).sort("timestamp", -1).limit(200))

    def upsertConversationVectors(self, user_id: str, model: str, entries: list[dict]) -> None:
        from pymongo import UpdateOne
        operations = []
        for entry in entries:
            key = hashlib.sha256(
                f"{user_id}:{entry['timestamp']}:{entry['role']}:{entry['text']}".encode("utf-8")
            ).hexdigest()
            operations.append(UpdateOne(
                {"user_id": user_id, "key": key},
                {"$set": {"user_id": user_id, "key": key, "model": model, **entry}},
                upsert=True,
            ))
        if operations:
            self.conversation_vector_collection.bulk_write(operations, ordered=False)
            stale_keys = [
                row["key"] for row in self.conversation_vector_collection.find(
                    {"user_id": user_id}, {"key": 1, "_id": 0}
                ).sort("timestamp", -1).skip(200)
            ]
            if stale_keys:
                self.conversation_vector_collection.delete_many(
                    {"user_id": user_id, "key": {"$in": stale_keys}}
                )

    def addProcedureProposal(self, proposal: dict) -> None:
        if self.procedure_proposal_collection.count_documents(
            {"user_id": proposal["user_id"], "status": "pending"}
        ) >= 100:
            raise ValueError("Too many pending routine proposals")
        self.procedure_proposal_collection.insert_one(proposal)

    def getProcedureProposal(self, proposal_id: str) -> dict | None:
        return self.procedure_proposal_collection.find_one(
            {"proposal_id": proposal_id}, {"_id": 0}
        )

    def listProcedureProposals(self, status: str = "pending") -> list[dict]:
        return list(self.procedure_proposal_collection.find(
            {"status": status}, {"_id": 0}
        ).sort("created_at", -1).limit(100))

    def approveProcedureProposal(self, proposal_id: str, reviewed_by: str) -> bool:
        proposal = self.getProcedureProposal(proposal_id)
        if not proposal or proposal.get("status") != "pending":
            return False
        dbname = proposal["database"]
        existing = self.approved_procedure_collection.find_one(
            {"database": dbname, "name": proposal["name"]}
        )
        if existing and existing.get("proposal_id") != proposal_id:
            raise ValueError("A saved routine with this name already exists")
        approved = {**proposal, "status": "approved", "reviewed_by": reviewed_by}
        self.approved_procedure_collection.replace_one(
            {"proposal_id": proposal_id}, approved, upsert=True
        )
        self.procedure_proposal_collection.update_one(
            {"proposal_id": proposal_id, "status": "pending"},
            {"$set": {"status": "approved", "reviewed_by": reviewed_by}},
        )
        return True

    def rejectProcedureProposal(self, proposal_id: str, reviewed_by: str) -> bool:
        result = self.procedure_proposal_collection.update_one(
            {"proposal_id": proposal_id, "status": "pending"},
            {"$set": {"status": "rejected", "reviewed_by": reviewed_by}},
        )
        return result.modified_count == 1

    def revokeApprovedProcedure(self, proposal_id: str, reviewed_by: str) -> bool:
        result = self.approved_procedure_collection.update_one(
            {"proposal_id": proposal_id, "status": "approved"},
            {"$set": {"status": "revoked", "reviewed_by": reviewed_by}},
        )
        return result.modified_count == 1

    def listApprovedProcedures(self, user_id: str, dbname: str) -> list[dict]:
        return list(self.approved_procedure_collection.find(
            {"user_id": user_id, "database": dbname, "status": "approved"},
            {"_id": 0, "sql": 0},
        ).sort("name", 1))

    def getApprovedProcedure(self, proposal_id: str, user_id: str, dbname: str) -> dict | None:
        return self.approved_procedure_collection.find_one(
            {
                "proposal_id": proposal_id, "user_id": user_id,
                "database": dbname, "status": "approved",
            },
            {"_id": 0},
        )

    def getCollectionInstance(self):
        return self.collection

    def getMongoClient(self):
        return self.mongoclient

    def getDatabaseInstance(self):
        return self.database
