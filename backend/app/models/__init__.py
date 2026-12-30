"""Importing this package registers every table on Base.metadata (Alembic needs that)."""
from app.models.agents import (AgentApp, AgentAuthCode, AgentCall, AgentProfile, AgentProfileVersion, AgentSpend,
                               AgentToken)
from app.models.b2b import (Award, GoodsReceipt, OrgBudget, PurchaseOrder, Rfq, RfqDelivery, RfqLine, RfqQuestion,
                            RfqSupplier, SupplierInvoice, SupplierQuote, SupplierQuoteVersion)
from app.models.catalogue import (Category, Coupon, DeliveryRule, MatchDecision, Offer, OfferChange, PriceHistory,
                                  PriceStep, Product, ProductAttribute, ProductCorrection, ReturnRule, Variant)
from app.models.feeds import Feed, FeedMapping, FeedRowError, FeedRun, Job
from app.models.identity import (Address, AppUser, LoginFailure, Merchant, MerchantBankAccount, MerchantDocument,
                                 MerchantScore, Notification, OneTimeCode, Organization, StoredFile, UserSession)
from app.models.orders import (Approval, CustomerOrder, OrderLine, PaymentEvent, PaymentIntent, Refund, ReturnLine,
                               ReturnRequest, Shipment, ShipmentEvent)
from app.models.platform import AiCall, AuditEvent, IdempotencyKey, OpsCase
from app.models.pricing import CartItem, Quote, QuoteLine, SearchResult, SearchSession, StockReservation

__all__ = [name for name in dir() if name[0].isupper()]
