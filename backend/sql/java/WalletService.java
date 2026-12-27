package com.shuxuetiku.billing.service;

import com.shuxuetiku.billing.entity.Wallet;
import com.shuxuetiku.billing.entity.WalletLedger;
import com.shuxuetiku.billing.repository.WalletLedgerRepository;
import com.shuxuetiku.billing.repository.WalletRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 余额账户服务：开通、充值、按量扣费、冻结结算，以及测试版日限额。
 *
 * <p>口径见《进度跟踪表》第六章：
 * <ul>
 *   <li>学生版 / 教师版 / 测试版挂在个人账号，学校版是校级余额池；</li>
 *   <li>单价按版本取值，扣费时固化到流水，便于对账；</li>
 *   <li>扣费以 requestId 幂等，同一请求只扣一次。</li>
 * </ul>
 */
@Service
public class WalletService {

    private static final Logger log = LoggerFactory.getLogger(WalletService.class);

    /** 金额统一 4 位小数，与 wallet / wallet_ledger 精度一致 */
    private static final int MONEY_SCALE = 4;

    /** 测试版折扣：学生/教师版单价的 1 折 */
    private static final BigDecimal TEST_DISCOUNT = new BigDecimal("0.1");

    /** 测试版单日调用上限 */
    private static final int TEST_DAILY_LIMIT = 200;

    /** 开通赠送的体验金 */
    private static final Map<Wallet.PlanCode, BigDecimal> INITIAL_GIFT = new HashMap<>();

    /** 余额提醒阈值 */
    private static final Map<Wallet.PlanCode, BigDecimal> LOW_BALANCE_THRESHOLD = new HashMap<>();

    /** 学生版可计费项 */
    private static final Map<String, BigDecimal> STUDENT_PRICES = new HashMap<>();

    /** 教师版 / 学校版可计费项（含学生版全部 + 教学类） */
    private static final Map<String, BigDecimal> TEACHER_PRICES = new HashMap<>();

    /** 测试版（1 折） */
    private static final Map<String, BigDecimal> TEST_PRICES = new HashMap<>();

    static {
        INITIAL_GIFT.put(Wallet.PlanCode.STUDENT, new BigDecimal("5.00"));
        INITIAL_GIFT.put(Wallet.PlanCode.TEACHER, new BigDecimal("20.00"));
        INITIAL_GIFT.put(Wallet.PlanCode.TEST, new BigDecimal("5.00"));
        INITIAL_GIFT.put(Wallet.PlanCode.SCHOOL, BigDecimal.ZERO);

        LOW_BALANCE_THRESHOLD.put(Wallet.PlanCode.STUDENT, new BigDecimal("5.00"));
        LOW_BALANCE_THRESHOLD.put(Wallet.PlanCode.TEACHER, new BigDecimal("20.00"));
        LOW_BALANCE_THRESHOLD.put(Wallet.PlanCode.TEST, new BigDecimal("1.00"));
        LOW_BALANCE_THRESHOLD.put(Wallet.PlanCode.SCHOOL, new BigDecimal("200.00"));

        STUDENT_PRICES.put("ai_analysis", new BigDecimal("0.30"));
        STUDENT_PRICES.put("ai_grade", new BigDecimal("0.50"));
        STUDENT_PRICES.put("ai_variant", new BigDecimal("0.30"));
        STUDENT_PRICES.put("export_pdf", new BigDecimal("1.00"));
        STUDENT_PRICES.put("export_answer_sheet", new BigDecimal("2.00"));
        STUDENT_PRICES.put("export_report", new BigDecimal("1.00"));
        STUDENT_PRICES.put("storage_overage", new BigDecimal("5.00"));

        TEACHER_PRICES.putAll(STUDENT_PRICES);
        TEACHER_PRICES.put("teacher_grade", new BigDecimal("0.20"));
        TEACHER_PRICES.put("assignment_publish", new BigDecimal("0.10"));
        TEACHER_PRICES.put("import_question", new BigDecimal("0.01"));
        TEACHER_PRICES.put("export_blueprint", new BigDecimal("1.50"));

        TEACHER_PRICES.forEach((item, price) ->
                TEST_PRICES.put(item, price.multiply(TEST_DISCOUNT).setScale(MONEY_SCALE, RoundingMode.HALF_UP)));
    }

    private final WalletRepository walletRepository;
    private final WalletLedgerRepository ledgerRepository;

    public WalletService(WalletRepository walletRepository, WalletLedgerRepository ledgerRepository) {
        this.walletRepository = walletRepository;
        this.ledgerRepository = ledgerRepository;
    }

    // ------------------------------------------------------------------
    // 开通与查询
    // ------------------------------------------------------------------

    /** 个人账户：不存在则按版本开通并赠送体验金；已存在直接返回（版本不覆盖） */
    @Transactional
    public Wallet getOrCreateUserWallet(Long userId, Wallet.PlanCode plan) {
        if (plan == Wallet.PlanCode.SCHOOL) {
            throw BillingException.invalidPlan("学校版账户必须挂在 schoolId 下");
        }
        Optional<Wallet> existing = walletRepository.findByUserId(userId);
        if (existing.isPresent()) {
            return existing.get();
        }
        Wallet wallet = new Wallet();
        wallet.setOwnerType(Wallet.OwnerType.USER);
        wallet.setUserId(userId);
        wallet.setPlanCode(plan);
        wallet.setStatus(Wallet.Status.ACTIVE);
        wallet.setBalance(BigDecimal.ZERO.setScale(MONEY_SCALE));
        wallet.setLowBalanceThreshold(LOW_BALANCE_THRESHOLD.getOrDefault(plan, new BigDecimal("5.00")));
        wallet.setDailyLimit(plan == Wallet.PlanCode.TEST ? TEST_DAILY_LIMIT : null);
        wallet = walletRepository.save(wallet);

        BigDecimal gift = INITIAL_GIFT.getOrDefault(plan, BigDecimal.ZERO);
        if (gift.signum() > 0) {
            walletRepository.credit(wallet.getId(), gift);
            Wallet after = walletRepository.findById(wallet.getId()).orElse(wallet);
            writeLedger(wallet.getId(), WalletLedger.EntryType.RECHARGE, null,
                    BigDecimal.ONE, gift, gift, after.getBalance(), "gift-initial", null, "体验金",
                    null, null);
            return after;
        }
        return wallet;
    }

    /** 学校版账户：校级余额池，按合同预充，不赠送体验金 */
    @Transactional
    public Wallet getOrCreateSchoolWallet(Long schoolId) {
        Optional<Wallet> existing = walletRepository.findBySchoolId(schoolId);
        if (existing.isPresent()) {
            return existing.get();
        }
        Wallet wallet = new Wallet();
        wallet.setOwnerType(Wallet.OwnerType.SCHOOL);
        wallet.setSchoolId(schoolId);
        wallet.setPlanCode(Wallet.PlanCode.SCHOOL);
        wallet.setStatus(Wallet.Status.ACTIVE);
        wallet.setBalance(BigDecimal.ZERO.setScale(MONEY_SCALE));
        wallet.setLowBalanceThreshold(LOW_BALANCE_THRESHOLD.get(Wallet.PlanCode.SCHOOL));
        return walletRepository.save(wallet);
    }

    public Wallet get(Long walletId) {
        return walletRepository.findById(walletId)
                .orElseThrow(() -> BillingException.notFound("余额账户不存在：" + walletId));
    }

    public Optional<Wallet> findByUser(Long userId) {
        return walletRepository.findByUserId(userId);
    }

    public Optional<Wallet> findBySchool(Long schoolId) {
        return walletRepository.findBySchoolId(schoolId);
    }

    /** 版本变更（升级 / 降级）：同步提醒阈值与测试版日限额 */
    @Transactional
    public Wallet changePlan(Long walletId, Wallet.PlanCode plan) {
        if (plan == Wallet.PlanCode.SCHOOL) {
            throw BillingException.invalidPlan("学校版账户不能通过个人账户升级");
        }
        Wallet wallet = get(walletId);
        wallet.setPlanCode(plan);
        wallet.setLowBalanceThreshold(LOW_BALANCE_THRESHOLD.getOrDefault(plan, new BigDecimal("5.00")));
        wallet.setDailyLimit(plan == Wallet.PlanCode.TEST ? TEST_DAILY_LIMIT : null);
        return walletRepository.save(wallet);
    }

    // ------------------------------------------------------------------
    // 充值
    // ------------------------------------------------------------------

    /** 充值入账；测试版不可充值，由调用方按版本拦截 */
    @Transactional
    public Wallet recharge(Long walletId, BigDecimal amount, Long operatorId, String note) {
        if (amount == null || amount.signum() <= 0) {
            throw BillingException.invalidAmount("充值金额必须大于 0");
        }
        Wallet wallet = get(walletId);
        if (wallet.getPlanCode() == Wallet.PlanCode.TEST) {
            throw BillingException.unavailable("测试版不可充值");
        }
        walletRepository.credit(walletId, amount.setScale(MONEY_SCALE, RoundingMode.HALF_UP));
        Wallet after = get(walletId);
        writeLedger(walletId, WalletLedger.EntryType.RECHARGE, null,
                BigDecimal.ONE, amount, amount, after.getBalance(), null, operatorId, note,
                null, null);
        return after;
    }

    // ------------------------------------------------------------------
    // 计费
    // ------------------------------------------------------------------

    /** 报价：按版本取单价，返回 quantity × unitPrice（4 位小数） */
    public BigDecimal quote(Wallet.PlanCode plan, String itemCode, BigDecimal quantity) {
        if (quantity == null || quantity.signum() <= 0) {
            throw BillingException.invalidAmount("计费数量必须大于 0");
        }
        BigDecimal unitPrice = priceOf(plan, itemCode);
        return unitPrice.multiply(quantity).setScale(MONEY_SCALE, RoundingMode.HALF_UP);
    }

    /**
     * 直接扣费（适合无长耗时的即时调用）。
     *
     * <p>幂等：同一 (walletId, requestId) 已扣过则直接返回原流水；
     * 并发下由 wallet_ledger 的唯一索引兜底，冲突时整个事务回滚，不会重复扣费。
     */
    @Transactional
    public WalletLedger charge(ChargeCommand command) {
        if (command.requestId() == null || command.requestId().isBlank()) {
            throw BillingException.requestIdRequired();
        }
        Optional<WalletLedger> done = ledgerRepository
                .findByWalletIdAndRequestId(command.walletId(), command.requestId());
        if (done.isPresent()) {
            return done.get();
        }

        Wallet wallet = get(command.walletId());
        if (wallet.getStatus() != Wallet.Status.ACTIVE) {
            throw BillingException.unavailable("余额账户不可用：" + wallet.getStatus());
        }
        BigDecimal amount = quote(wallet.getPlanCode(), command.itemCode(), command.quantity());
        consumeTestQuotaIfNeeded(wallet);

        if (walletRepository.deduct(wallet.getId(), amount) == 0) {
            throw BillingException.insufficient();
        }
        Wallet after = get(wallet.getId());
        WalletLedger ledger = writeLedger(wallet.getId(), WalletLedger.EntryType.CONSUME,
                command.itemCode(), command.quantity(), amount, amount.negate(), after.getBalance(),
                command.requestId(), command.operatorId(), command.note(),
                command.relatedType(), command.relatedId());
        warnIfLowBalance(after);
        return ledger;
    }

    /** 预冻结：长耗时任务（AI 批改、PDF 转换）开始前占用额度 */
    @Transactional
    public void freeze(Long walletId, BigDecimal amount) {
        if (amount == null || amount.signum() <= 0) {
            throw BillingException.invalidAmount("冻结金额必须大于 0");
        }
        if (walletRepository.freeze(walletId, amount.setScale(MONEY_SCALE, RoundingMode.HALF_UP)) == 0) {
            throw BillingException.insufficient();
        }
    }

    /** 释放冻结（调用失败、超时） */
    @Transactional
    public void release(Long walletId, BigDecimal amount) {
        if (amount == null || amount.signum() <= 0) {
            throw BillingException.invalidAmount("释放金额必须大于 0");
        }
        walletRepository.release(walletId, amount.setScale(MONEY_SCALE, RoundingMode.HALF_UP));
    }

    /** 冻结转扣费（调用成功），写入消费流水 */
    @Transactional
    public WalletLedger settle(ChargeCommand command) {
        if (command.requestId() == null || command.requestId().isBlank()) {
            throw BillingException.requestIdRequired();
        }
        Optional<WalletLedger> done = ledgerRepository
                .findByWalletIdAndRequestId(command.walletId(), command.requestId());
        if (done.isPresent()) {
            return done.get();
        }
        Wallet wallet = get(command.walletId());
        BigDecimal amount = quote(wallet.getPlanCode(), command.itemCode(), command.quantity());
        if (walletRepository.settleFrozen(wallet.getId(), amount) == 0) {
            throw BillingException.insufficient();
        }
        Wallet after = get(wallet.getId());
        WalletLedger ledger = writeLedger(wallet.getId(), WalletLedger.EntryType.CONSUME,
                command.itemCode(), command.quantity(), amount, amount.negate(), after.getBalance(),
                command.requestId(), command.operatorId(), command.note(),
                command.relatedType(), command.relatedId());
        warnIfLowBalance(after);
        return ledger;
    }

    /** 低余额账户（按各自阈值） */
    public List<Wallet> listLowBalanceWallets() {
        return walletRepository.findLowBalanceWallets();
    }

    // ------------------------------------------------------------------
    // 内部
    // ------------------------------------------------------------------

    private void consumeTestQuotaIfNeeded(Wallet wallet) {
        if (wallet.getPlanCode() != Wallet.PlanCode.TEST) {
            return;
        }
        LocalDate today = LocalDate.now();
        walletRepository.resetDailyUsage(wallet.getId(), today);
        if (walletRepository.increaseDailyUsage(wallet.getId()) == 0) {
            throw BillingException.quotaExceeded();
        }
    }

    private BigDecimal priceOf(Wallet.PlanCode plan, String itemCode) {
        Map<String, BigDecimal> catalog = switch (plan) {
            case STUDENT -> STUDENT_PRICES;
            case TEACHER, SCHOOL -> TEACHER_PRICES;
            case TEST -> TEST_PRICES;
        };
        BigDecimal price = catalog.get(itemCode);
        if (price != null) {
            return price;
        }
        if (TEACHER_PRICES.containsKey(itemCode)) {
            // 计费项存在，但当前版本未开通（如学生版使用班级作业）
            throw BillingException.itemNotAllowed(itemCode, plan.name().toLowerCase());
        }
        throw BillingException.unknownItem(itemCode);
    }

    private WalletLedger writeLedger(Long walletId,
                                     WalletLedger.EntryType entryType,
                                     String itemCode,
                                     BigDecimal quantity,
                                     BigDecimal unitPrice,
                                     BigDecimal amount,
                                     BigDecimal balanceAfter,
                                     String requestId,
                                     Long operatorId,
                                     String note,
                                     String relatedType,
                                     Long relatedId) {
        WalletLedger ledger = new WalletLedger();
        ledger.setWalletId(walletId);
        ledger.setEntryType(entryType);
        ledger.setItemCode(itemCode);
        ledger.setQuantity(quantity);
        ledger.setUnitPrice(unitPrice);
        ledger.setAmount(amount);
        ledger.setBalanceAfter(balanceAfter);
        ledger.setRequestId(requestId);
        ledger.setOperatorId(operatorId);
        ledger.setNote(note);
        ledger.setRelatedType(relatedType);
        ledger.setRelatedId(relatedId);
        WalletLedger saved = ledgerRepository.save(ledger);
        log.info("钱包流水 wallet={} type={} item={} amount={} balanceAfter={}",
                walletId, entryType, itemCode, amount, balanceAfter);
        return saved;
    }

    private void warnIfLowBalance(Wallet wallet) {
        if (wallet.isLowBalance()) {
            log.warn("余额偏低 wallet={} plan={} balance={} threshold={}",
                    wallet.getId(), wallet.getPlanCode(), wallet.getBalance(), wallet.getLowBalanceThreshold());
        }
    }

    /**
     * 扣费请求。
     *
     * @param walletId    余额账户
     * @param itemCode    计费项（ai_analysis / ai_grade / export_pdf …）
     * @param quantity    数量（份 / 题 / GB·月）
     * @param requestId   幂等键，必填
     * @param relatedType 关联对象类型，可空
     * @param relatedId   关联对象 ID，可空
     * @param operatorId  操作人，可空
     * @param note        备注，可空
     */
    public record ChargeCommand(
            Long walletId,
            String itemCode,
            BigDecimal quantity,
            String requestId,
            String relatedType,
            Long relatedId,
            Long operatorId,
            String note
    ) {
        public static ChargeCommand of(Long walletId, String itemCode, BigDecimal quantity, String requestId) {
            return new ChargeCommand(walletId, itemCode, quantity, requestId, null, null, null, null);
        }
    }
}
