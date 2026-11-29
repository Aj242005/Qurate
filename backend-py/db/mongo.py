from pymongo import MongoClient
from models import userModel
import datetime
import hashlib


class MongoDB:
    def __init__(self, uri: str):
        self.mongoclient = MongoClient(uri)
        self.database = self.mongoclient["main-db"]
        self.collection = self.database["user"]
        self.chat_collection = self.database["chat_history"]
        self.schema_vector_collection = self.database["schema_vectors"]
        self.conversation_vector_collection = self.database["conversation_vectors"]
        self.procedure_proposal_collection = self.database["procedure_proposals"]
        self.approved_procedure_collection = self.database["approved_procedures"]

    def addUserInfoToDB(self, userInfo: userModel.User):
        try:
            user_dict = userInfo.model_dump(mode="json")
            response = self.collection.insert_one(user_dict)
            return {
                "status": 201,
                "message": f"User with name : {userInfo.name} have been added to the database",
                "anotherValid": {"inserted_id": str(response.inserted_id)}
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
    def appendChatMessage(self, user_id: str, role: str, content: str, response_obj: dict) -> dict:
        """
        Appends one turn to the user's chat history.
        role: "user" | "assistant"
        content: the raw user prompt or assistant text summary
        response_obj: the full typed response dict {"type":..., "response":...}
        """
        try:
            turn = {
                "role": role,
                "content": content,
                "response": response_obj,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
            result = self.chat_collection.update_one(
                {"user_id": user_id},
                {
                    "$push": {"history": {"$each": [turn], "$slice": -200}},
                    "$setOnInsert": {"user_id": user_id}
                },
                upsert=True
            )
            return {
                "status": 201,
                "message": "Chat turn appended",
                "anotherValid": {"modified": result.modified_count}
            }
        except Exception as e:
            return {
                "status": 504,
                "message": "Error appending chat message",
                "anotherValid": str(e)
            }

    def getChatHistory(self, user_id: str, limit: int = 20) -> dict:
        """Returns the last `limit` turns for a user."""
        try:
            doc = self.chat_collection.find_one(
                {"user_id": user_id}, {"history": {"$slice": -limit}}
            )
            if not doc:
                return {"status": 200, "message": "No history yet", "anotherValid": []}
            history = doc.get("history", [])
            return {
                "status": 200,
                "message": "Chat history retrieved",
                "anotherValid": history[-limit:]
            }
        except Exception as e:
            return {
                "status": 505,
                "message": "Error retrieving chat history",
                "anotherValid": str(e)
            }

    def clearChatHistory(self, user_id: str) -> dict:
        try:
            self.chat_collection.update_one(
                {"user_id": user_id},
                {"$set": {"history": []}}
            )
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
