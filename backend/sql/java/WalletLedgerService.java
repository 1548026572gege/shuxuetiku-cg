package com.shuxuetiku.billing.service;

import com.shuxuetiku.billing.entity.WalletLedger;
import com.shuxuetiku.billing.repository.WalletLedgerRepository;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

/**
 * 流水查询与月度账单服务（只读）。
 *
 * <p>对应第六章账单规则：每月 1 日生成上月账单，
 * 学校版可按成员账户汇总，明细可按计费项分组导出。
 */
@Service
@Transactional(readOnly = true)
public class WalletLedgerService {

    private final WalletLedgerRepository ledgerRepository;

    public WalletLedgerService(WalletLedgerRepository ledgerRepository) {
        this.ledgerRepository = ledgerRepository;
    }

    /** 按幂等键查流水：判断某次请求是否已经扣过费 */
    public Optional<WalletLedger> findByIdempotencyKey(Long walletId, String requestId) {
        return ledgerRepository.findByWalletIdAndRequestId(walletId, requestId);
    }

    public boolean isCharged(Long walletId, String requestId) {
        return ledgerRepository.existsByWalletIdAndRequestId(walletId, requestId);
    }

    /** 明细分页：时间段 [start, end)，itemCode 为空表示全部计费项 */
    public Page<WalletLedger> page(Long walletId,
                                   LocalDateTime start,
                                   LocalDateTime end,
                                   String itemCode,
                                   Pageable pageable) {
        return ledgerRepository.search(walletId, itemCode, start, end, pageable);
    }

    /** 按关联对象反查（某道题的 AI 解析扣了几次、某份试卷导出花了多少） */
    public List<WalletLedger> findByRelated(String relatedType, Long relatedId) {
        return ledgerRepository.findByRelatedTypeAndRelatedId(relatedType, relatedId);
    }

    /** 单账户月度账单 */
    public MonthlyStatement monthlyStatement(Long walletId, YearMonth month) {
        LocalDateTime start = month.atDay(1).atStartOfDay();
        LocalDateTime end = start.plusMonths(1);
        return new MonthlyStatement(
                walletId,
                month.toString(),
                sum(walletId, WalletLedger.EntryType.CONSUME, start, end),
                sum(walletId, WalletLedger.EntryType.RECHARGE, start, end),
                sum(walletId, WalletLedger.EntryType.REFUND, start, end),
                ledgerRepository.countByWalletIdAndCreatedAtGreaterThanEqualAndCreatedAtLessThan(walletId, start, end),
                itemRows(walletId, start, end)
        );
    }

    /** 学校版月度账单：把成员账户合并汇总 */
    public SchoolStatement schoolStatement(Collection<Long> walletIds, YearMonth month) {
        LocalDateTime start = month.atDay(1).atStartOfDay();
        LocalDateTime end = start.plusMonths(1);
        long entries = 0;
        for (Long walletId : walletIds) {
            entries += ledgerRepository
                    .countByWalletIdAndCreatedAtGreaterThanEqualAndCreatedAtLessThan(walletId, start, end);
        }
        return new SchoolStatement(
                List.copyOf(walletIds),
                month.toString(),
                sumByWallets(walletIds, WalletLedger.EntryType.CONSUME, start, end),
                sumByWallets(walletIds, WalletLedger.EntryType.RECHARGE, start, end),
                sumByWallets(walletIds, WalletLedger.EntryType.REFUND, start, end),
                entries
        );
    }

    /** 按计费项分组（账单明细行） */
    public List<ItemRow> itemSummary(Long walletId, YearMonth month) {
        return itemRows(walletId, month.atDay(1).atStartOfDay(), month.atDay(1).atStartOfDay().plusMonths(1));
    }

    private BigDecimal sum(Long walletId, WalletLedger.EntryType entryType,
                           LocalDateTime start, LocalDateTime end) {
        BigDecimal value = ledgerRepository.sumAmount(walletId, entryType, start, end);
        return value == null ? zero() : value;
    }

    private BigDecimal sumByWallets(Collection<Long> walletIds, WalletLedger.EntryType entryType,
                                    LocalDateTime start, LocalDateTime end) {
        if (walletIds.isEmpty()) {
            return zero();
        }
        BigDecimal value = ledgerRepository.sumAmountByWallets(walletIds, entryType, start, end);
        return value == null ? zero() : value;
    }

    private List<ItemRow> itemRows(Long walletId, LocalDateTime start, LocalDateTime end) {
        List<ItemRow> rows = new ArrayList<>();
        for (WalletLedgerRepository.ItemSummary item : ledgerRepository.summarizeByItem(
                walletId, WalletLedger.EntryType.CONSUME, start, end)) {
            rows.add(new ItemRow(item.getItemCode(), item.getTimes(), item.getQuantity(), item.getAmount()));
        }
        return rows;
    }

    private static BigDecimal zero() {
        return BigDecimal.ZERO.setScale(4);
    }

    /**
     * 账单明细行。
     *
     * @param itemCode 计费项
     * @param times    调用次数
     * @param quantity 数量合计（份 / 题 / GB·月）
     * @param amount   金额合计（消费为负）
     */
    public record ItemRow(String itemCode, Long times, BigDecimal quantity, BigDecimal amount) {
    }

    /**
     * 单账户月度账单。
     *
     * @param consumed  消费合计（负）
     * @param recharged 充值合计（正）
     * @param refunded  退回合计（正）
     * @param net       当月净变动 = consumed + recharged + refunded
     * @param entries   当月流水条数
     */
    public record MonthlyStatement(Long walletId,
                                   String period,
                                   BigDecimal consumed,
                                   BigDecimal recharged,
                                   BigDecimal refunded,
                                   long entries,
                                   List<ItemRow> items) {
        public BigDecimal net() {
            return consumed.add(recharged).add(refunded);
        }
    }

    /** 学校版月度账单（多成员账户合并） */
    public record SchoolStatement(List<Long> walletIds,
                                  String period,
                                  BigDecimal consumed,
                                  BigDecimal recharged,
                                  BigDecimal refunded,
                                  long entries) {
        public BigDecimal net() {
            return consumed.add(recharged).add(refunded);
        }
    }
}
