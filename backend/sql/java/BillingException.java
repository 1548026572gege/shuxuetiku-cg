package com.shuxuetiku.billing.service;

/**
 * 计费异常：统一带错误码，便于接口层映射 HTTP 状态与前端提示。
 */
public class BillingException extends RuntimeException {

    /** 错误码 */
    private final String code;

    public BillingException(String code, String message) {
        super(message);
        this.code = code;
    }

    public String getCode() {
        return code;
    }

    public static BillingException notFound(String message) {
        return new BillingException("WALLET_NOT_FOUND", message);
    }

    public static BillingException unavailable(String message) {
        return new BillingException("WALLET_UNAVAILABLE", message);
    }

    public static BillingException insufficient() {
        return new BillingException("INSUFFICIENT_BALANCE", "余额不足，请先充值");
    }

    public static BillingException itemNotAllowed(String itemCode, String plan) {
        return new BillingException(
                "ITEM_NOT_ALLOWED",
                "当前版本（" + plan + "）不支持计费项：" + itemCode
        );
    }

    public static BillingException unknownItem(String itemCode) {
        return new BillingException("UNKNOWN_ITEM", "未知计费项：" + itemCode);
    }

    public static BillingException invalidPlan(String message) {
        return new BillingException("INVALID_PLAN", message);
    }

    public static BillingException requestIdRequired() {
        return new BillingException("REQUEST_ID_REQUIRED", "扣费请求必须携带 requestId");
    }

    public static BillingException invalidAmount(String message) {
        return new BillingException("INVALID_AMOUNT", message);
    }

    public static BillingException quotaExceeded() {
        return new BillingException("DAILY_QUOTA_EXCEEDED", "测试额度已用完，请明日再试");
    }
}
