"""Tenant of the current request."""
from fastapi import Header, HTTPException


def tenant_header(x_tenant_id: str = Header(..., alias='X-Tenant-Id')):
    tenant = x_tenant_id.strip()
    if not tenant:
        raise HTTPException(400, 'X-Tenant-Id must not be empty')
    return tenant
