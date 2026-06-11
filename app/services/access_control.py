"""Role-based access control (RBAC) service.

Implements branch-scoped access control for the Risk AI Agent.
Users can only access documents and data within their authorised
branch scope. All access attempts are audit-logged.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException

from app.core.auth import AzureAuthHelper
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Role definitions and their access scopes
ROLES = {
    "branch_rmo": "Branch Risk Management Officer — own branch customers only",
    "branch_analyst": "Credit Analyst — own branch customers only",
    "regional_manager": "Regional Risk Manager — all branches in their region",
    "head_office": "Head Office Risk Team — all branches",
}


class AccessController:
    """Manages role-based access control for document and data access.

    Enforces branch-level data governance by verifying user permissions
    before any data access. Generates OData filter strings for Azure AI
    Search to enforce access at the search layer.
    """

    def __init__(self, auth_helper: Optional[AzureAuthHelper] = None) -> None:
        """Initialise the access controller.

        Args:
            auth_helper: Optional AzureAuthHelper instance.
        """
        self._settings = get_settings()
        self._auth = auth_helper or AzureAuthHelper()

    def verify_access(
        self,
        user_email: str,
        branch_code: str,
        customer_id: Optional[str] = None,
    ) -> dict:
        """Verify if a user has access to the requested branch/customer.

        Checks the user's role and branch assignments against the
        requested branch_code. Raises HTTP 403 if access is denied.

        Args:
            user_email: Email of the user requesting access.
            branch_code: Branch code the user is trying to access.
            customer_id: Optional customer ID for additional scoping.

        Returns:
            dict: Access verification result containing:
                - allowed: bool indicating access granted
                - reason: Explanation string
                - scope: The user's access scope description

        Raises:
            HTTPException: 403 if access is denied.
        """
        user_scope = self.get_user_scope(user_email)
        role = user_scope.get("role", "")
        branches = user_scope.get("branches", [])
        regions = user_scope.get("regions", [])

        allowed = False
        reason = ""
        scope = ""

        if role == "head_office":
            allowed = True
            reason = "Head office user — full access to all branches."
            scope = "all_branches"
        elif role == "regional_manager":
            # Regional managers access all branches in their assigned regions
            if branch_code in branches:
                allowed = True
                reason = f"Regional manager — access granted for branch {branch_code}."
                scope = f"region:{','.join(regions)}"
            else:
                reason = (
                    f"Regional manager does not have access to branch {branch_code}. "
                    f"Authorised branches: {', '.join(branches)}."
                )
        elif role in ("branch_rmo", "branch_analyst"):
            if branch_code in branches:
                allowed = True
                reason = f"Branch user — access granted for own branch {branch_code}."
                scope = f"branch:{branch_code}"
            else:
                reason = (
                    f"User is assigned to branch(es) {', '.join(branches)}. "
                    f"Access to branch {branch_code} is denied."
                )
        else:
            reason = f"Unknown role '{role}'. Access denied."

        # Log the access attempt
        self.log_access(
            user_email=user_email,
            action="verify_access",
            resource=f"branch:{branch_code}" + (f"/customer:{customer_id}" if customer_id else ""),
            allowed=allowed,
        )

        if not allowed:
            logger.warning(
                "Access denied for %s to branch %s: %s",
                user_email, branch_code, reason,
            )
            raise HTTPException(status_code=403, detail=reason)

        return {"allowed": allowed, "reason": reason, "scope": scope}

    def get_user_scope(self, user_email: str) -> dict:
        """Retrieve the user's role and branch assignments.

        Fetches user profile from CosmosDB UserProfiles container.
        Returns the user's role, assigned branches, and regions.

        Args:
            user_email: Email of the user to look up.

        Returns:
            dict: User scope containing:
                - role: The user's RBAC role string
                - branches: List of branch codes the user can access
                - regions: List of region codes (for regional managers)
        """
        try:
            client = self._auth.get_cosmos_client()
            database = client.get_database_client(self._settings.cosmos_database)
            container = database.get_container_client("UserProfiles")

            query = (
                "SELECT c.role, c.branches, c.regions "
                "FROM c WHERE c.email = @email"
            )
            parameters = [{"name": "@email", "value": user_email}]

            items = list(
                container.query_items(
                    query=query,
                    parameters=parameters,
                    enable_cross_partition_query=True,
                )
            )

            if items:
                profile = items[0]
                return {
                    "role": profile.get("role", ""),
                    "branches": profile.get("branches", []),
                    "regions": profile.get("regions", []),
                }
            else:
                logger.warning("No user profile found for %s", user_email)
                return {"role": "", "branches": [], "regions": []}

        except Exception as e:
            logger.error("Failed to fetch user scope: %s", str(e))
            return {"role": "", "branches": [], "regions": []}

    def get_branch_filter(self, user_email: str) -> str:
        """Generate Azure AI Search OData filter for the user's branch access.

        Creates an OData filter expression that restricts search results
        to only documents in branches the user is authorised to access.

        Args:
            user_email: Email of the user to generate filter for.

        Returns:
            str: OData filter string for Azure AI Search.
                Example: "branch_code eq 'BR001' or branch_code eq 'BR002'"
        """
        user_scope = self.get_user_scope(user_email)
        role = user_scope.get("role", "")
        branches = user_scope.get("branches", [])

        if role == "head_office":
            # Head office can see everything — no filter needed
            return ""

        if not branches:
            # No branches assigned — return impossible filter
            return "branch_code eq '__NO_ACCESS__'"

        # Build OR filter for all accessible branches
        filter_parts = [f"branch_code eq '{branch}'" for branch in branches]
        filter_expression = " or ".join(filter_parts)

        logger.info(
            "Generated branch filter for %s: %s", user_email, filter_expression
        )
        return filter_expression

    def log_access(
        self,
        user_email: str,
        action: str,
        resource: str,
        allowed: bool,
    ) -> None:
        """Write an audit log entry to CosmosDB AuditLog container.

        Records all access attempts (both successful and denied) for
        compliance and security monitoring.

        Args:
            user_email: Email of the user performing the action.
            action: Description of the action attempted.
            resource: Resource being accessed (branch, customer, document).
            allowed: Whether the access was granted.
        """
        try:
            client = self._auth.get_cosmos_client()
            database = client.get_database_client(self._settings.cosmos_database)
            container = database.get_container_client("AuditLog")

            log_entry = {
                "id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "user_email": user_email,
                "action": action,
                "resource": resource,
                "allowed": allowed,
                "partition_key": user_email,
            }

            container.create_item(item=log_entry)
            logger.debug(
                "Audit log: user=%s action=%s resource=%s allowed=%s",
                user_email, action, resource, allowed,
            )
        except Exception as e:
            # Audit logging should not break the main flow
            logger.error("Failed to write audit log: %s", str(e))
