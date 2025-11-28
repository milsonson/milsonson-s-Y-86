# 标准库：sys 负责读写 stdin/stdout，并输出调试信息到 stderr
import sys
# json 用于将模拟状态序列化为 JSON 方便对比答案
import json
# re 用于解析 .yo 文本中的地址与数据字段
import re
# argparse 解析命令行参数，决定运行模式与输出形式
import argparse
# defaultdict 在统计计数时提供便捷的缺省值字典
from collections import defaultdict

"""
Y86-64 模拟器（逐行注释版）

核心要点：
- 解析 .yo 文本为内存镜像（小端序）。
- 单步解释执行 Y86-64 指令，维护 PC、寄存器、条件码与状态码。
- 每执行完一条指令输出一次快照（与 answer 内答案严格对齐）。
- 特殊边界：call/push 导致栈指针下移为负时，判定 ADR（STAT=3），不写内存。
- 扩展：支持五级流水线模拟（带转发/气泡控制）、执行统计、轻量日志与快速反汇编。
"""

# icode 常量（方便流水线/追踪复用），按《CS:APP》Y86-64 编码约定
I_HALT = 0x0
I_NOP = 0x1
I_RRMOVQ = 0x2
I_IRMOVQ = 0x3
I_RMMOVQ = 0x4
I_MRMOVQ = 0x5
I_OPQ = 0x6
I_JXX = 0x7
I_CALL = 0x8
I_RET = 0x9
I_PUSHQ = 0xA
I_POPQ = 0xB

# 状态码：与参考答案保持一致
STAT_AOK = 1
STAT_HLT = 2
STAT_ADR = 3
STAT_INS = 4

# RNONE 在编码里用作“无寄存器”占位
RNONE = 0xF
# 便于日志/统计时将 icode 映射为可读名称
INSTR_NAMES = {
    I_HALT: "halt",
    I_NOP: "nop",
    I_RRMOVQ: "rrmovq/cmovxx",
    I_IRMOVQ: "irmovq",
    I_RMMOVQ: "rmmovq",
    I_MRMOVQ: "mrmovq",
    I_OPQ: "opq",
    I_JXX: "jXX",
    I_CALL: "call",
    I_RET: "ret",
    I_PUSHQ: "pushq",
    I_POPQ: "popq",
}


def to_u64(x: int) -> int:
    """将任意整数截断为 64 位无符号（Python int）"""
    # 通过与 0xFFFFFFFFFFFFFFFF 相与，保留低 64 位
    return x & 0xFFFFFFFFFFFFFFFF


def to_s64(x: int) -> int:
    """将数值视为 64 位带符号数并返回 Python int 表示"""
    # 先做无符号截断，确保高位不会超过 64 位
    x = to_u64(x)
    # 若最高位（第 63 位）为 1，则视为负数并减去 2^64
    return x if x < (1 << 63) else x - (1 << 64)


def cond_holds_flags(ifun: int, ZF: int, SF: int, OF: int) -> bool:
    """cmovXX/jXX 的条件判断（独立函数，流水线与顺序解释共用）"""
    # ifun=0：无条件成立
    if ifun == 0:
        return True
    # ifun=1：<=，当 SF^OF 或 ZF 为 1
    if ifun == 1:
        return (SF ^ OF) or ZF
    # ifun=2：<，当 SF^OF 为 1
    if ifun == 2:
        return (SF ^ OF) == 1
    # ifun=3：==，当 ZF 为 1
    if ifun == 3:
        return ZF == 1
    # ifun=4：!=，当 ZF 为 0
    if ifun == 4:
        return ZF == 0
    # ifun=5：>=，当 SF^OF 为 0
    if ifun == 5:
        return (SF ^ OF) == 0
    # ifun=6：>，当 SF^OF 为 0 且 ZF 为 0
    if ifun == 6:
        return ((SF ^ OF) == 0) and (ZF == 0)
    # 其他未定义 ifun 视为条件不成立
    return False


class Memory:
    """按字节存储的内存模型，提供小端读写与 8 字节对齐导出"""

    def __init__(self):
        # 稀疏内存：仅保存写入过的字节，未写入默认读取为 0
        self.bytes = {}

    def load_byte(self, addr: int, b: int):
        # 写入单字节
        self.bytes[addr] = b & 0xFF

    def load_chunk(self, addr: int, data: bytes):
        # 按顺序装载一段字节串（用于 .yo 数据）
        for i, v in enumerate(data):
            self.load_byte(addr + i, v)  # 逐字节写入内存

    def read_u8(self, addr: int) -> int:
        # 读取单字节；未命中返回 0
        return self.bytes.get(addr, 0)

    def read_u64(self, addr: int) -> int:
        # 小端读取 8 字节为无符号 64 位整数
        val = 0
        # 按低字节到高字节累加（addr+i）
        for i in range(8):
            val |= self.read_u8(addr + i) << (8 * i)
        return to_u64(val)

    def write_u64(self, addr: int, val: int):
        # 小端写入 8 字节
        val = to_u64(val)
        for i in range(8):
            self.load_byte(addr + i, (val >> (8 * i)) & 0xFF)

    def dump_chunks(self):
        # 导出非零的 8 字节对齐块（地址升序），值以带符号 64 位表示
        addrs = set((a // 8) * 8 for a in self.bytes.keys())  # 找到所有涉及的 8 字节块
        d = {}
        for a in sorted(addrs):        # 地址从小到大遍历
            v = self.read_u64(a)       # 读取该 8 字节的值
            if v != 0:
                d[a] = to_s64(v)       # 非零才记录，节省输出
        return d


class StatsCollector:
    """简单统计器：指令计数、分支、内存访问与栈异常"""

    def __init__(self):
        # 累计退休指令条数
        self.total = 0
        # 按 icode 分类的计数表
        self.icodes = defaultdict(int)
        # 分支执行次数（条件成立与否均计入）
        self.branch_exec = 0
        # 被采纳的分支次数
        self.branch_taken = 0
        # 读取的总字节数
        self.mem_read = 0
        # 写入的总字节数
        self.mem_write = 0
        # ADR 异常出现次数
        self.adr_events = 0

    def record(self, meta: dict):
        # meta 由解释器或流水线在指令退休时提供
        if not meta:
            return  # 空元信息直接跳过
        icode = meta.get("icode")   # 指令类型
        stat = meta.get("stat")     # 最终状态
        if icode is None:
            return  # 无有效 icode 不计入统计
        # 总数 +1
        self.total += 1
        # 每种 icode 单独加 1
        self.icodes[icode] += 1
        # 若包含条件分支信息则统计是否采取
        if meta.get("branch_taken") is not None:
            self.branch_exec += 1
            if meta["branch_taken"]:
                self.branch_taken += 1
        # 内存访问次数按字节累加
        self.mem_read += meta.get("mem_read", 0)
        self.mem_write += meta.get("mem_write", 0)
        # ADR 事件单独计数
        if stat == STAT_ADR:
            self.adr_events += 1

    def summary(self):
        # 返回统计汇总：总条数、各 icode 次数、分支/访存/ADR 数据
        return {
            "total": self.total,  # 退休指令总数
            "per_icode": {INSTR_NAMES.get(k, hex(k)): v for k, v in sorted(self.icodes.items())},  # 各 icode 计数
            "branch": {"executed": self.branch_exec, "taken": self.branch_taken},  # 分支执行/命中次数
            "mem_bytes": {"read": self.mem_read, "write": self.mem_write},  # 访存读/写字节数
            "adr_events": self.adr_events,  # 栈下溢事件
        }


REG_NAMES = [
    "rax",  # 通用寄存器 0
    "rcx",  # 1
    "rdx",  # 2
    "rbx",  # 3
    "rsp",  # 4：栈指针
    "rbp",  # 5
    "rsi",  # 6
    "rdi",  # 7
    "r8",   # 8
    "r9",   # 9
    "r10",  # 10
    "r11",  # 11
    "r12",  # 12
    "r13",  # 13
    "r14",  # 14
]

def reg_name(idx: int) -> str:
    # 超界或 RNONE 时返回占位字符串
    return REG_NAMES[idx] if 0 <= idx < len(REG_NAMES) else "RNONE"


class Simulator:
    """指令解释器：维护 PC/REG/CC/STAT，按字节流解码并执行"""

    def __init__(self, mem: Memory):
        self.mem = mem                 # 内存镜像
        self.reg = [0] * 15            # 15 个通用寄存器（索引与 REG_NAMES 对应）
        self.PC = 0                    # 程序计数器，从 0 开始
        # 条件码初始为 ZF=1, SF=0, OF=0（与用例对齐）
        self.ZF = 1
        self.SF = 0
        self.OF = 0
        # 当前状态码：默认 AOK，执行 halt/非法/栈下溢时更新
        self.STAT = STAT_AOK  # 1=AOK, 2=HLT, 3=ADR, 4=INS

    def get_reg(self, idx: int) -> int:
        # 读取寄存器值（保持为 64 位无符号）
        return to_u64(self.reg[idx])

    def set_reg(self, idx: int, val: int):
        # 写寄存器时统一做 64 位截断
        self.reg[idx] = to_u64(val)

    def cond_holds(self, ifun: int) -> bool:
        """cmovXX/jXX 的条件判断
        约定：ifun
          0: 无条件 (rrmovq/jmp)
          1: le  (SF^OF) | ZF
          2: l   (SF^OF)
          3: e   ZF
          4: ne  !ZF
          5: ge  !(SF^OF)
          6: g   !(SF^OF) & !ZF
        """
        # 条件判断直接复用独立函数，以便流水线和顺序解释共享逻辑
        return cond_holds_flags(ifun, self.ZF, self.SF, self.OF)

    def set_cc(self, op: int, a: int, b: int, r: int):
        """根据运算结果设置条件码
        op 含义：0=add, 1=sub(b-a), 2=and, 3=xor
        a/b 为原始操作数（64 位），r 为结果
        """
        # 将操作数与结果都视为带符号数便于判断符号位
        sa = to_s64(a)
        sb = to_s64(b)
        sr = to_s64(r)
        # 溢出规则按有符号整数推导
        if op == 0:  # add：同号相加得异号时溢出
            self.OF = 1 if ((sa >= 0 and sb >= 0 and sr < 0) or (sa < 0 and sb < 0 and sr >= 0)) else 0
        elif op == 1:  # sub: 计算 b-a；符号判断与 add 类似
            self.OF = 1 if ((sb >= 0 and sa < 0 and sr < 0) or (sb < 0 and sa >= 0 and sr >= 0)) else 0
        else:          # and/xor 不会产生有符号溢出
            self.OF = 0
        # ZF：结果是否为 0；SF：结果是否为负（带符号）
        self.ZF = 1 if to_u64(r) == 0 else 0
        self.SF = 1 if sr < 0 else 0

    def step(self, states, hook=None):
        """执行一条指令并把快照加入 states；返回是否继续执行"""
        # 当前指令地址
        pc = self.PC
        # 取第一个字节（高 4 位为 icode，低 4 位为 ifun）
        byte0 = self.mem.read_u8(pc)
        icode = (byte0 >> 4) & 0xF
        ifun = byte0 & 0xF
        # meta 用于统计与日志：包含 icode/ifun、分支结果、访存等
        meta = {
            "pc": pc,               # 当前 PC
            "icode": icode,         # 指令码
            "ifun": ifun,           # 功能码
            "branch_taken": None,   # 分支是否命中（默认为 None）
            "mem_read": 0,          # 本条指令读取的字节数
            "mem_write": 0,         # 本条指令写入的字节数
            "stat": self.STAT,      # 当前状态码
        }

        # halt：立即置 HLT 并输出快照
        if icode == 0x0:  # halt
            self.STAT = 2
            meta["stat"] = self.STAT
            # halt 也要把当前状态写入输出
            states.append(self.snapshot())
            if hook:
                hook(meta)
            return False

        # 辅助读取：reg 字节与 8 字节立即数
        def get_regbyte(addr):
            b = self.mem.read_u8(addr)
            return (b >> 4) & 0xF, b & 0xF  # 高 4 位 rA，低 4 位 rB

        def get_imm64(addr):
            return self.mem.read_u64(addr)

        # 缺省顺序 PC 前移字节数；next_pc 非空时优先生效（跳转/调用）
        advance = 1
        next_pc = None

        # 逐个 icode 解码执行
        if icode == 0x1:  # nop
            # nop 不做任何状态修改，只是 PC+1
            advance = 1

        elif icode == 0x2:  # cmovxx / rrmovq
            rA, rB = get_regbyte(pc + 1)
            advance = 2
            # 满足条件则把 rA 值写入 rB
            cond = self.cond_holds(ifun)
            meta["branch_taken"] = cond  # cmovxx 也记录条件结果
            if cond and rA != 0xF and rB != 0xF:
                self.set_reg(rB, self.get_reg(rA))

        elif icode == 0x3:  # irmovq V, rB  (F,rB), imm64
            rA, rB = get_regbyte(pc + 1)
            valC = get_imm64(pc + 2)  # 读取 8 字节立即数
            advance = 10
            if rB != 0xF:
                self.set_reg(rB, valC)  # 写入目标寄存器

        elif icode == 0x4:  # rmmovq rA, D(rB)
            rA, rB = get_regbyte(pc + 1)
            valC = get_imm64(pc + 2)
            advance = 10
            # 有符号位移 D + rB
            addr = to_u64(self.get_reg(rB) + to_s64(valC))  # 有效地址 = rB + D
            self.mem.write_u64(addr, self.get_reg(rA))      # 存储 rA 到内存
            meta["mem_write"] = 8

        elif icode == 0x5:  # mrmovq D(rB), rA
            rA, rB = get_regbyte(pc + 1)
            valC = get_imm64(pc + 2)
            advance = 10
            addr = to_u64(self.get_reg(rB) + to_s64(valC))  # 有效地址 = rB + D
            self.set_reg(rA, self.mem.read_u64(addr))       # 读取并写入 rA
            meta["mem_read"] = 8

        elif icode == 0x6:  # OPq rA, rB
            rA, rB = get_regbyte(pc + 1)
            advance = 2
            a = self.get_reg(rA)  # 源操作数 A
            b = self.get_reg(rB)  # 源/目的操作数 B
            # 注意语义：对 rB 进行运算（目的寄存器是 rB）
            if ifun == 0:      # addq: rB = rB + rA
                r = to_u64(b + a)
                self.set_cc(0, a, b, r)
            elif ifun == 1:    # subq: rB = rB - rA
                r = to_u64(b - a)
                self.set_cc(1, a, b, r)
            elif ifun == 2:    # andq
                r = to_u64(b & a)
                self.set_cc(2, a, b, r)
            elif ifun == 3:    # xorq
                r = to_u64(b ^ a)
                self.set_cc(3, a, b, r)
            else:
                r = b          # 未定义 ifun：按原值写回
            self.set_reg(rB, r)

        elif icode == 0x7:  # jXX dest
            dest = get_imm64(pc + 1)  # 跳转目标地址
            advance = 9
            # 条件满足则跳转，否则顺序执行
            cond = self.cond_holds(ifun)
            meta["branch_taken"] = cond
            if cond:
                next_pc = to_u64(dest)

        elif icode == 0x8:  # call dest
            dest = get_imm64(pc + 1)
            advance = 9
            ret_addr = to_u64(pc + advance)  # 返回地址 = 本指令后地址
            # push 返回地址：先 rsp -= 8，再写 [rsp] = ret_addr
            rsp = self.get_reg(4)
            new_rsp_signed = to_s64(rsp) - 8
            # 与答案一致：即使下溢，也先把 rsp 更新为负，再报错并停止
            self.set_reg(4, new_rsp_signed)
            if new_rsp_signed < 0:
                # 地址错误：不写内存，PC 停在 call 上，立刻导出快照
                self.STAT = 3
                meta["stat"] = self.STAT
                states.append(self.snapshot())
                if hook:
                    hook(meta)
                return False
            new_rsp = to_u64(new_rsp_signed)
            self.mem.write_u64(new_rsp, ret_addr)
            next_pc = to_u64(dest)
            meta["mem_write"] = 8

        elif icode == 0x9:  # ret
            advance = 1
            rsp = self.get_reg(4)               # 读取当前栈顶
            ret_addr = self.mem.read_u64(rsp)    # 取出返回地址
            self.set_reg(4, to_u64(rsp + 8))     # rsp 上移
            next_pc = to_u64(ret_addr)           # 跳转到返回地址
            meta["mem_read"] = 8

        elif icode == 0xA:  # pushq rA
            rA, rB = get_regbyte(pc + 1)
            advance = 2
            valA = self.get_reg(rA)
            rsp = self.get_reg(4)
            new_rsp_signed = to_s64(rsp) - 8
            # 更新 rsp 后判断是否为负；若负则 ADR
            self.set_reg(4, new_rsp_signed)
            if new_rsp_signed < 0:
                self.STAT = 3
                meta["stat"] = self.STAT
                states.append(self.snapshot())
                if hook:
                    hook(meta)
                return False
            new_rsp = to_u64(new_rsp_signed)
            self.mem.write_u64(new_rsp, valA)
            meta["mem_write"] = 8

        elif icode == 0xB:  # popq rA
            rA, rB = get_regbyte(pc + 1)
            advance = 2
            rsp = self.get_reg(4)                # 当前栈顶
            valM = self.mem.read_u64(rsp)        # 读取栈顶 8 字节
            self.set_reg(4, to_u64(rsp + 8))     # rsp 上移
            self.set_reg(rA, valM)               # 写回 rA
            meta["mem_read"] = 8

        else:
            # 无效指令：置 INS 并停止
            self.STAT = 4
            states.append(self.snapshot())
            return False

        # 正常顺序推进 PC，或采用跳转目标 PC
        if next_pc is None:
            self.PC = to_u64(pc + advance)
        else:
            self.PC = next_pc

        # 记录本步快照
        states.append(self.snapshot())
        meta["stat"] = self.STAT
        if hook:
            hook(meta)
        return True

    def reg_dump(self):
        # 导出寄存器：值以带符号 64 位表示
        d = {}
        for i, name in enumerate(REG_NAMES):
            d[name] = to_s64(self.get_reg(i))  # 逐个转换后写入字典
        return d

    def cc_dump(self):
        # 导出条件码
        return {"OF": self.OF, "SF": self.SF, "ZF": self.ZF}

    def snapshot(self):
        # 生成当前状态快照（字典），用于写入 JSON
        return {
            "CC": self.cc_dump(),            # 条件码
            "MEM": self.mem.dump_chunks(),   # 非零内存块
            "PC": to_s64(self.PC),           # 当前 PC（带符号）
            "REG": self.reg_dump(),          # 寄存器文件快照
            "STAT": self.STAT,               # 状态码
        }


class PipelineSimulator:
    """五级流水线版 Y86-64 模拟器（接近《CS:APP》psim 语义）"""

    def __init__(self, mem: Memory, max_cycle: int = 100000, trace: bool = False, dump_mem: bool = True, stats: StatsCollector = None, retire_log: bool = False):
        self.mem = mem
        # 物理寄存器文件（15 个通用寄存器）
        self.reg = [0] * 15
        # 条件码初始值
        self.ZF = 1
        self.SF = 0
        self.OF = 0
        # 当前周期号
        self.cycle = 0
        # 周期上限，防止死循环
        self.max_cycle = max_cycle
        # trace 开关：是否把流水线每周期状态打印到 stderr
        self.trace = trace
        # dump_mem 控制 snapshot 是否包含内存（减少输出体积）
        self.dump_mem = dump_mem
        # exec_stats 保存统计收集器
        self.exec_stats = stats
        # retire_log 开关：是否在退休时打印日志
        self.retire_log = retire_log

        # 流水线寄存器初始化（F/D/E/M/W 阶段）
        self.F = {"predPC": 0}
        self.D = self._bubble_d()
        self.E = self._bubble_e()
        self.M = self._bubble_m()
        self.W = self._bubble_w()

        # 中间值：供转发/PC 选择
        self.m_valM = 0
        self.m_stat = STAT_AOK
        self.e_Cnd = True

        # 执行指标：累计退休条数
        self.metrics = {"retired": 0}

    def _bubble_d(self, pc: int = 0):
        # D 阶段气泡：置成 nop，并记住当前 pc 方便调试
        return {
            "stat": STAT_AOK,  # 状态 AOK
            "icode": I_NOP,    # 插入 nop
            "ifun": 0,         # 功能码清零
            "rA": RNONE,       # 无效寄存器 A
            "rB": RNONE,       # 无效寄存器 B
            "valC": 0,         # 立即数字段清零
            "valP": 0,         # 顺序 PC 清零
            "pc": pc,          # 保留当前 pc 作为上下文
        }

    def _bubble_e(self):
        # E 阶段气泡：所有目的/源寄存器均设 RNONE
        return {
            "stat": STAT_AOK,  # 状态 AOK
            "icode": I_NOP,    # 插入 nop
            "ifun": 0,         # 功能码清零
            "valC": 0,         # 立即数清零
            "valA": 0,         # valA 清零
            "valB": 0,         # valB 清零
            "dstE": RNONE,     # 无目的寄存器
            "dstM": RNONE,     # 无内存目的
            "srcA": RNONE,     # 无源寄存器 A
            "srcB": RNONE,     # 无源寄存器 B
            "pc": 0,           # PC 置零
        }

    def _bubble_m(self):
        # M 阶段气泡：提供默认的 Cnd/访存计数字段
        return {
            "stat": STAT_AOK,       # 状态 AOK
            "icode": I_NOP,         # nop
            "ifun": 0,              # 功能码 0
            "Cnd": True,            # 条件默认真
            "valE": 0,              # ALU 结果清零
            "valA": 0,              # valA 清零
            "dstE": RNONE,          # 无 ALU 写回
            "dstM": RNONE,          # 无内存写回
            "pc": 0,                # PC 置零
            "branch_taken": None,   # 分支信息清空
            "mem_read": 0,          # 读字节数 0
            "mem_write": 0,         # 写字节数 0
        }

    def _bubble_w(self):
        # W 阶段气泡：记录访存统计字段，便于退休时收集
        return {
            "stat": STAT_AOK,       # 状态 AOK
            "icode": I_NOP,         # nop
            "ifun": 0,              # 功能码 0
            "valE": 0,              # ALU 结果
            "valM": 0,              # MEM 结果
            "dstE": RNONE,          # 无 ALU 目的
            "dstM": RNONE,          # 无 MEM 目的
            "pc": 0,                # PC
            "branch_taken": None,   # 分支信息
            "mem_read": 0,          # 读字节
            "mem_write": 0,         # 写字节
        }

    def reg_dump(self):
        # 将物理寄存器值转换为带符号显示，便于对齐参考答案
        return {name: to_s64(to_u64(self.reg[i])) for i, name in enumerate(REG_NAMES)}

    def cc_dump(self):
        # 直接导出当前条件码寄存器
        return {"OF": self.OF, "SF": self.SF, "ZF": self.ZF}

    def get_reg(self, idx: int) -> int:
        # 从寄存器文件读取并做 64 位截断
        return to_u64(self.reg[idx])

    def set_reg(self, idx: int, val: int):
        # 写寄存器时同样保持 64 位范围
        self.reg[idx] = to_u64(val)

    def _trace_line(self, d_out, e_out, m_out):
        if not self.trace:
            return
        w_stat = self.W["stat"]
        w_pc = self.W.get("pc", 0)
        # 打印 W/E/M 阶段的关键信息，便于观察流水
        info = f"[cycle {self.cycle:4d}] W: {INSTR_NAMES.get(self.W['icode'], 'unk'):6} pc={to_s64(w_pc):5d} stat={w_stat}"
        info += f" | E: {INSTR_NAMES.get(e_out['icode'], 'unk'):6} pc={to_s64(e_out.get('pc', 0)):5d}"
        info += f" | M: stat={m_out['stat']}"
        print(info, file=sys.stderr)

    def select_pc(self) -> int:
        # 分支预测错误纠正（M 阶段）：使用 valA（顺序地址）
        if self.M["icode"] == I_JXX and not self.M.get("Cnd", True):
            return self.M.get("valA", 0)
        # RET 优先，其次分支纠正，否则沿用预测 PC
        if self.M["icode"] == I_RET:
            return self.m_valM                    # M 阶段发现 RET，使用刚读出的返回地址
        if self.W["icode"] == I_RET:
            return self.W.get("valM", 0)         # W 阶段也可能有 RET，次优先级
        if self.E["icode"] == I_JXX and not self.e_Cnd:
            return self.E.get("valA", 0)         # 条件跳转失败：改用顺序地址
        return self.F["predPC"]

    def fetch_stage(self):
        # 取指 + 预测 PC（对跳转/调用直接预测到目标）
        pc = self.select_pc()
        byte0 = self.mem.read_u8(pc)               # 取首字节
        icode = (byte0 >> 4) & 0xF                 # 高 4 位是 icode
        ifun = byte0 & 0xF                         # 低 4 位是 ifun
        instr_valid = icode in INSTR_NAMES         # 判断是否合法指令
        stat = STAT_AOK                            # 默认状态 AOK
        if not instr_valid:
            stat = STAT_INS                        # 非法指令 -> INS
        elif icode == I_HALT:
            stat = STAT_HLT                        # halt 在取指阶段即判定 HLT

        # 是否需要寄存器编码字节/立即数
        need_regids = icode in (I_RRMOVQ, I_IRMOVQ, I_RMMOVQ, I_MRMOVQ, I_OPQ, I_PUSHQ, I_POPQ)
        need_valC = icode in (I_IRMOVQ, I_RMMOVQ, I_MRMOVQ, I_JXX, I_CALL)
        # 初始化各字段
        rA = RNONE
        rB = RNONE
        valC = 0
        cursor = pc + 1                            # cursor 指向下一读取位置
        if need_regids:
            regbyte = self.mem.read_u8(cursor)     # 读取寄存器字节
            cursor += 1
            rA = (regbyte >> 4) & 0xF              # 高 4 位 rA
            rB = regbyte & 0xF                     # 低 4 位 rB
        if need_valC:
            valC = self.mem.read_u64(cursor)       # 读取 8 字节立即数
            cursor += 8
        valP = to_u64(cursor)                      # 顺序执行时的下一 PC
        predPC = valC if icode in (I_JXX, I_CALL) else valP  # 简单预测策略
        return {
            "stat": stat,      # 取指状态
            "icode": icode,    # 指令码
            "ifun": ifun,      # 功能码
            "rA": rA,          # rA 编码
            "rB": rB,          # rB 编码
            "valC": valC,      # 立即数
            "valP": valP,      # 顺序下一 PC
            "predPC": predPC,  # 预测的下一 PC
            "pc": pc,          # 当前 PC
        }

    def _srcA(self, icode, rA):
        # 根据 icode 决定源寄存器 A 的选择
        if icode in (I_RRMOVQ, I_RMMOVQ, I_OPQ, I_PUSHQ):
            return rA
        if icode in (I_POPQ, I_RET):
            return 4  # rsp
        return RNONE

    def _srcB(self, icode, rB):
        # 根据 icode 决定源寄存器 B 的选择
        if icode in (I_RMMOVQ, I_MRMOVQ, I_OPQ):
            return rB
        if icode in (I_CALL, I_PUSHQ, I_RET, I_POPQ):
            return 4
        return RNONE

    def _dstE(self, icode, rB):
        # ALU 结果的目的寄存器
        if icode in (I_RRMOVQ, I_IRMOVQ, I_OPQ):
            return rB
        if icode in (I_CALL, I_PUSHQ, I_RET, I_POPQ):
            return 4
        return RNONE

    def _dstM(self, icode, rA):
        # 内存读出的目的寄存器
        if icode in (I_MRMOVQ, I_POPQ):
            return rA
        return RNONE

    def _forward_value(self, reg_id: int, e_out):
        # 自前递 + 来自 M/W 阶段的转发，避免等待寄存器写回
        if reg_id == RNONE:
            return 0
        # 优先使用当前周期 E 阶段计算出的 valE（旁路）
        if reg_id == e_out.get("dstE", RNONE):
            return e_out["valE"]
        # 其次使用 
        # M 阶段的内存读出值
        if reg_id == self.M.get("dstM", RNONE):
            return self.m_valM
        # M 阶段 ALU 结果
        if reg_id == self.M.get("dstE", RNONE):
            return self.M.get("valE", 0)
        # W 阶段的 MEM/ALU 写回值
        if reg_id == self.W.get("dstM", RNONE):
            return self.W.get("valM", 0)
        if reg_id == self.W.get("dstE", RNONE):
            return self.W.get("valE", 0)
        # 都没有命中则回退到寄存器文件
        return self.get_reg(reg_id)

    def decode_stage(self, e_out):
        icode = self.D["icode"]
        rA = self.D["rA"]
        rB = self.D["rB"]
        # 计算需要的源/目的寄存器编号
        srcA = self._srcA(icode, rA)
        srcB = self._srcB(icode, rB)
        dstE = self._dstE(icode, rB)
        dstM = self._dstM(icode, rA)

        # valA：对 call/jXX 使用 valP 作为返回地址/顺序地址，否则从转发/寄存器取值
        valA = self.D["valP"] if icode in (I_CALL, I_JXX) else self._forward_value(srcA, e_out)
        # valB 始终通过转发逻辑（或寄存器）获得
        valB = self._forward_value(srcB, e_out)
        return {
            "stat": self.D["stat"],  # D 阶段状态
            "icode": icode,          # 指令码
            "ifun": self.D["ifun"],  # 功能码
            "valC": self.D["valC"],  # 立即数
            "valA": valA,            # 经过转发选择后的 valA
            "valB": valB,            # 经过转发选择后的 valB
            "dstE": dstE,            # ALU 结果目的寄存器
            "dstM": dstM,            # 内存读目的寄存器
            "srcA": srcA,            # 源寄存器 A
            "srcB": srcB,            # 源寄存器 B
            "pc": self.D["pc"],      # 指令 PC
        }

    def _alu(self, alufun: int, a: int, b: int):
        # ALU 核心：根据 alufun 执行 add/sub/and/xor
        if alufun == 0:  # add
            return to_u64(b + a)
        if alufun == 1:  # sub b-a
            return to_u64(b - a)
        if alufun == 2:  # and
            return to_u64(b & a)
        if alufun == 3:  # xor
            return to_u64(b ^ a)
        # 默认回退到 add，保持与 psim 行为一致
        return to_u64(b + a)

    def _set_cc(self, op: int, a: int, b: int, r: int):
        # 按 op 更新条件码，逻辑与顺序解释版保持一致
        sa = to_s64(a)
        sb = to_s64(b)
        sr = to_s64(r)
        if op == 0:
            self.OF = 1 if ((sa >= 0 and sb >= 0 and sr < 0) or (sa < 0 and sb < 0 and sr >= 0)) else 0
        elif op == 1:
            self.OF = 1 if ((sb >= 0 and sa < 0 and sr < 0) or (sb < 0 and sa >= 0 and sr >= 0)) else 0
        else:
            self.OF = 0
        self.ZF = 1 if to_u64(r) == 0 else 0
        self.SF = 1 if sr < 0 else 0

    def execute_stage(self):
        # ALU 计算、条件判断、更新 CC
        icode = self.E["icode"]
        ifun = self.E["ifun"]
        valA = self.E["valA"]
        valB = self.E["valB"]
        valC = self.E["valC"]
        dstE = self.E["dstE"]
        dstM = self.E["dstM"]

        # 选择 ALU 输入 A
        if icode in (I_RRMOVQ, I_OPQ):
            aluA = valA
        elif icode in (I_IRMOVQ, I_RMMOVQ, I_MRMOVQ):
            aluA = valC
        elif icode in (I_CALL, I_PUSHQ):
            aluA = to_u64(-8)
        elif icode in (I_RET, I_POPQ):
            aluA = 8
        else:
            aluA = 0

        # 选择 ALU 输入 B
        if icode in (I_RMMOVQ, I_MRMOVQ, I_OPQ, I_CALL, I_PUSHQ, I_RET, I_POPQ):
            aluB = valB
        elif icode in (I_RRMOVQ, I_IRMOVQ):
            aluB = 0
        else:
            aluB = 0

        # ALU 功能：OPq 时由 ifun 指定，否则默认 add
        alufun = ifun if icode == I_OPQ else 0
        valE = self._alu(alufun, aluA, aluB)

        # 对条件跳转/条件移动计算条件是否成立
        Cnd = True
        if icode in (I_JXX, I_RRMOVQ):
            Cnd = cond_holds_flags(ifun, self.ZF, self.SF, self.OF)
        if icode == I_RRMOVQ and not Cnd:
            dstE = RNONE

        # 仅在无异常的情况下更新 CC
        if icode == I_OPQ and self.M["stat"] == STAT_AOK and self.W["stat"] == STAT_AOK:
            self._set_cc(ifun, aluA, aluB, valE)

        return {
            "stat": self.E["stat"],  # E 阶段状态
            "icode": icode,          # 指令码
            "ifun": ifun,            # 功能码
            "Cnd": Cnd,              # 条件是否成立
            "valE": valE,            # ALU 结果
            "valA": valA,            # 传递给 M/W 的 valA
            "dstE": dstE,            # ALU 写回寄存器
            "dstM": dstM,            # 内存写回寄存器
            "pc": self.E["pc"],      # 当前 PC
        }

    def memory_stage(self):
        # 访存 + 栈下溢检测（保持与顺序解释版一致）
        icode = self.M["icode"]
        stat = self.M["stat"]
        ifun = self.M.get("ifun", 0)
        valE = self.M.get("valE", 0)
        valA = self.M.get("valA", 0)

        valM = 0
        m_error = False
        mem_read = 0
        mem_write = 0

        def is_stack_underflow(addr: int) -> bool:
            return to_s64(addr) < 0

        if stat == STAT_AOK:
            # 写类指令：rmmovq/pushq/call
            if icode in (I_RMMOVQ, I_PUSHQ, I_CALL):
                if icode in (I_PUSHQ, I_CALL) and is_stack_underflow(valE):
                    stat = STAT_ADR
                    m_error = True
                else:
                    data = valA  # rmmovq 写 rA，push/call 写 valA（栈数据/返回地址）
                    self.mem.write_u64(valE, data)
                    mem_write = 8
            # 读类指令：mrmovq/popq/ret
            if icode in (I_MRMOVQ, I_POPQ, I_RET) and not m_error:
                addr = valE if icode == I_MRMOVQ else valA
                valM = self.mem.read_u64(addr)
                mem_read = 8

        self.m_valM = valM
        self.m_stat = stat
        # 对 jXX 记录分支是否命中，其余保持 None
        branch_taken = self.M.get("Cnd", True) if icode == I_JXX else None
        return {
            "stat": stat,                        # M 阶段状态（含 ADR/INS/HLT）
            "icode": icode,                      # 指令码
            "ifun": ifun,                        # 功能码
            "Cnd": self.M.get("Cnd", True),      # 条件成立位
            "valE": valE,                        # ALU 结果
            "valA": valA,                        # 传递的 valA（地址/数据）
            "valM": valM,                        # 内存读出值
            "dstE": self.M.get("dstE", RNONE),   # ALU 写回寄存器
            "dstM": self.M.get("dstM", RNONE),   # 内存写回寄存器
            "pc": self.M.get("pc", 0),           # PC
            "branch_taken": branch_taken,        # 分支是否命中
            "mem_read": mem_read,                # 本周期读字节数
            "mem_write": mem_write,              # 本周期写字节数
        }

    def writeback_stage(self):
        # ADR 仍写回 RSP（保持与顺序版下溢行为一致）
        if self.W["dstE"] != RNONE and self.W["stat"] in (STAT_AOK, STAT_ADR):
            self.set_reg(self.W["dstE"], self.W["valE"])
        if self.W["dstM"] != RNONE and self.W["stat"] in (STAT_AOK, STAT_ADR):
            self.set_reg(self.W["dstM"], self.W["valM"])
        if self.W["stat"] == STAT_AOK:
            self.metrics["retired"] += 1  # 仅 AOK 状态计入退休条数

    def _handle_retired(self, retired, is_final=False):
        if not retired or retired.get("icode") == I_NOP:
            return
        # 组装统计/日志需要的元信息
        meta = {
            "pc": retired.get("pc", 0),
            "icode": retired.get("icode"),
            "ifun": retired.get("ifun", 0),
            "branch_taken": retired.get("branch_taken"),
            "mem_read": retired.get("mem_read", 0),
            "mem_write": retired.get("mem_write", 0),
            "stat": retired.get("stat"),
        }
        # 若启用统计则记录
        if self.exec_stats:
            self.exec_stats.record(meta)
        # 若启用退休日志则输出一行信息
        if self.retire_log:
            name = INSTR_NAMES.get(meta["icode"], hex(meta["icode"]))
            binfo = ""
            if meta["branch_taken"] is not None:
                binfo = f" branch={'T' if meta['branch_taken'] else 'N'}"
            mem_info = ""
            if meta["mem_read"] or meta["mem_write"]:
                mem_info = f" mem(R{meta['mem_read']}/W{meta['mem_write']})"
            tag = "final" if is_final else "retire"
            print(f"[{tag:6}] pc={to_s64(meta['pc']):5d} {name}{binfo}{mem_info} stat={meta['stat']}", file=sys.stderr)

    def step(self, timeline):
        if self.cycle >= self.max_cycle:
            # 超过最大周期直接停止，防止陷入死循环
            return False

        retired_prev = dict(self.W)    # 记录上一周期的 W，用于统计/日志
        self.cycle += 1                # 周期号递增
        self.writeback_stage()         # 先执行写回（对上一周期输出）
        self._handle_retired(retired_prev)  # 处理退休统计/日志
        m_out = self.memory_stage()    # 本周期 M
        e_out = self.execute_stage()   # 本周期 E
        self.e_Cnd = e_out["Cnd"]      # 保存 E 阶段条件结果供 PC 选择
        d_out = self.decode_stage(e_out)  # 本周期 D
        f_out = self.fetch_stage()     # 本周期 F

        # 冒险处理：与《CS:APP》流水线控制逻辑保持一致
        load_use = self.E["icode"] in (I_MRMOVQ, I_POPQ) and self.E["dstM"] in (d_out["srcA"], d_out["srcB"])  # 读后用冒险
        ret_in_pipe = self.D["icode"] == I_RET or self.E["icode"] == I_RET or self.M["icode"] == I_RET         # 流水线中存在 ret
        mispred = self.E["icode"] == I_JXX and not e_out["Cnd"]                                                # 跳转预测失败

        # 控制信号：stall 或 bubble
        F_stall = load_use or ret_in_pipe
        D_stall = load_use
        D_bubble = (not load_use) and (mispred or ret_in_pipe)
        E_bubble = mispred or load_use
        M_bubble = self.m_stat in (STAT_ADR, STAT_INS, STAT_HLT) or self.W["stat"] in (STAT_ADR, STAT_INS, STAT_HLT)
        W_stall = False

        # F
        if not F_stall:
            self.F["predPC"] = f_out["predPC"]

        # D
        if D_stall:
            pass  # load-use 时保持 D 不变
        elif D_bubble:
            self.D = self._bubble_d(pc=f_out["pc"])
        else:
            self.D = {
                "stat": f_out["stat"],  # D 阶段状态
                "icode": f_out["icode"],  # 指令码
                "ifun": f_out["ifun"],  # 功能码
                "rA": f_out["rA"],  # rA 编码
                "rB": f_out["rB"],  # rB 编码
                "valC": f_out["valC"],  # 立即数
                "valP": f_out["valP"],  # 顺序下一 PC
                "pc": f_out["pc"],  # 当前 PC
            }

        # E
        if E_bubble:
            self.E = self._bubble_e()
        else:
            self.E = {
                "stat": d_out["stat"],  # E 阶段状态
                "icode": d_out["icode"],  # 指令码
                "ifun": d_out["ifun"],  # 功能码
                "valC": d_out["valC"],  # 立即数
                "valA": d_out["valA"],  # ALU 输入 A
                "valB": d_out["valB"],  # ALU 输入 B
                "dstE": d_out["dstE"],  # ALU 写回寄存器
                "dstM": d_out["dstM"],  # 内存写回寄存器
                "srcA": d_out["srcA"],  # 源寄存器 A
                "srcB": d_out["srcB"],  # 源寄存器 B
                "pc": d_out["pc"],  # 当前 PC
            }

        # M
        if M_bubble:
            self.M = self._bubble_m()
        else:
            self.M = {
                "stat": e_out["stat"],  # M 阶段状态
                "icode": e_out["icode"],  # 指令码
                "ifun": e_out["ifun"],  # 功能码
                "Cnd": e_out["Cnd"],  # 条件是否成立
                "valE": e_out["valE"],  # ALU 结果
                "valA": e_out["valA"],  # 供访存使用的地址/数据
                "dstE": e_out["dstE"],  # ALU 写回目的
                "dstM": e_out["dstM"],  # MEM 写回目的
                "pc": e_out["pc"],  # PC
            }

        # W
        if not W_stall:
            self.W = {
                "stat": m_out["stat"],                     # W 阶段状态
                "icode": m_out["icode"],                   # 指令码
                "ifun": m_out.get("ifun", 0),              # 功能码
                "valE": m_out["valE"],                     # ALU 结果
                "valM": m_out["valM"],                     # 内存读值
                "dstE": m_out["dstE"],                     # ALU 写回目的
                "dstM": m_out["dstM"],                     # 内存写回目的
                "pc": m_out["pc"],                         # 指令 PC
                "branch_taken": m_out.get("branch_taken"), # 分支是否命中（便于统计）
                "mem_read": m_out.get("mem_read", 0),      # 读字节数
                "mem_write": m_out.get("mem_write", 0),    # 写字节数
            }

        # 记录本周期快照
        timeline.append(self.snapshot())
        # 如开启 trace 则输出简版流水线状态
        self._trace_line(d_out, e_out, m_out)
        # 继续运行条件：W 阶段状态为 AOK
        cont = self.W["stat"] == STAT_AOK
        if not cont:
            self._handle_retired(self.W, is_final=True)
        return cont

    def snapshot(self):
        # PIPE 记录流水线寄存器快照，字段与教材一致
        pipe = {
            "F": {"predPC": to_s64(self.F["predPC"])},  # F 阶段：预测 PC
            "D": {
                "stat": self.D["stat"],
                "icode": self.D["icode"],
                "ifun": self.D["ifun"],
                "rA": self.D["rA"],
                "rB": self.D["rB"],
                "valC": to_s64(self.D["valC"]),
                "valP": to_s64(self.D["valP"]),
                "pc": to_s64(self.D["pc"]),
            },  # D 阶段寄存器
            "E": {
                "stat": self.E["stat"],
                "icode": self.E["icode"],
                "ifun": self.E["ifun"],
                "valC": to_s64(self.E["valC"]),
                "valA": to_s64(self.E["valA"]),
                "valB": to_s64(self.E["valB"]),
                "dstE": self.E["dstE"],
                "dstM": self.E["dstM"],
                "srcA": self.E["srcA"],
                "srcB": self.E["srcB"],
                "pc": to_s64(self.E["pc"]),
            },  # E 阶段寄存器
            "M": {
                "stat": self.M["stat"],
                "icode": self.M["icode"],
                "Cnd": self.M["Cnd"],
                "valE": to_s64(self.M["valE"]),
                "valA": to_s64(self.M["valA"]),
                "dstE": self.M["dstE"],
                "dstM": self.M["dstM"],
                "pc": to_s64(self.M["pc"]),
            },  # M 阶段寄存器
            "W": {
                "stat": self.W["stat"],
                "icode": self.W["icode"],
                "valE": to_s64(self.W["valE"]),
                "valM": to_s64(self.W["valM"]),
                "dstE": self.W["dstE"],
                "dstM": self.W["dstM"],
                "pc": to_s64(self.W["pc"]),
            },  # W 阶段寄存器
        }
        # ARCH 记录架构可见状态：STAT、寄存器、条件码与最后退休 PC
        arch = {
            "STAT": self.W["stat"],
            "REG": self.reg_dump(),
            "CC": self.cc_dump(),
            "LAST_PC": to_s64(self.W.get("pc", 0)),
        }
        # 可选：导出非零内存块
        if self.dump_mem:
            arch["MEM"] = self.mem.dump_chunks()
        return {"cycle": self.cycle, "PIPE": pipe, "ARCH": arch}

    def run(self):
        timeline = []
        # 持续执行 step，直至遇到非 AOK 状态或超过周期上限
        while self.step(timeline):
            pass
        return timeline  # 返回周期级快照

    def summary(self):
        retired = self.metrics["retired"]          # 已退休的指令数
        cycles = self.cycle                        # 总周期数
        cpi = float(cycles) / retired if retired else None  # CPI 为空时返回 None
        return {"cycles": cycles, "retired": retired, "CPI": cpi}  # 汇总为简洁字典


def parse_yo(stdin_text: str) -> Memory:
    """解析 .yo 文本，将字节流加载到内存指定地址
    仅关心左侧地址与紧随其后的十六进制字节串，忽略注释与汇编文本。
    """
    mem = Memory()
    # 遍历每一行并尝试匹配形如 "0x000: 30f2..." 的片段
    for line in stdin_text.splitlines():
        # 形如：0x000: 30f20a00000000000000 | 注释
        m = re.match(r"\s*0x([0-9a-fA-F]+):\s*([0-9a-fA-F ]*)", line)
        if not m:
            continue
        addr_hex = m.group(1)  # 起始地址的十六进制字符串
        # 去掉管道右侧注释与空格，仅保留 HEX 串
        bytes_hex = m.group(2).split("|")[0].strip().replace(" ", "")
        if bytes_hex == "":
            continue
        addr = int(addr_hex, 16)  # 将地址字符串转为整数
        # HEX 每两位一个字节
        bs = bytes(int(bytes_hex[i : i + 2], 16) for i in range(0, len(bytes_hex), 2))
        mem.load_chunk(addr, bs)  # 按顺序写入内存
    return mem  # 返回内存实例


def decode_one(mem: Memory, pc: int):
    byte0 = mem.read_u8(pc)                 # 取指首字节
    icode = (byte0 >> 4) & 0xF              # icode
    ifun = byte0 & 0xF                      # ifun
    instr_valid = icode in INSTR_NAMES      # 判断是否已知指令
    need_regids = icode in (I_RRMOVQ, I_IRMOVQ, I_RMMOVQ, I_MRMOVQ, I_OPQ, I_PUSHQ, I_POPQ)
    need_valC = icode in (I_IRMOVQ, I_RMMOVQ, I_MRMOVQ, I_JXX, I_CALL)
    rA = RNONE
    rB = RNONE
    valC = None
    cursor = pc + 1                         # 指向下一读取位置
    if need_regids:
        regbyte = mem.read_u8(cursor)       # 读取寄存器字节
        cursor += 1
        rA = (regbyte >> 4) & 0xF
        rB = regbyte & 0xF
    if need_valC:
        valC = mem.read_u64(cursor)         # 读取立即数
        cursor += 8
    length = cursor - pc                    # 指令总长度
    return {
        "pc": pc,                   # 指令地址
        "icode": icode,             # 指令码
        "ifun": ifun,               # 功能码
        "valid": instr_valid,       # 是否合法
        "rA": rA,                   # rA 编码
        "rB": rB,                   # rB 编码
        "valC": valC,               # 立即数（可能为 None）
        "len": length,              # 指令长度
        "has_valC": need_valC,      # 是否含立即数
        "has_reg": need_regids,     # 是否含寄存器字节
    }


def disassemble(mem: Memory, start: int = 0, max_bytes: int = 512, limit: int = 200):
    entries = []
    pc = start           # 当前解码地址
    consumed = 0         # 已消费的字节数
    for _ in range(limit):
        ins = decode_one(mem, pc)
        entries.append(ins)
        consumed += ins["len"]              # 累计长度
        pc = to_u64(pc + ins["len"])        # 移动到下一条
        # 遇到非法、halt 或超出字节上限则停止
        if not ins["valid"] or ins["icode"] == I_HALT or consumed >= max_bytes:
            break
    return entries  # 返回解码条目列表


def format_disasm_entry(mem: Memory, ins: dict) -> str:
    # 拼出指令字节的十六进制串
    bytes_hex = "".join(f"{mem.read_u8(ins['pc'] + i):02x}" for i in range(ins["len"]))
    head = f"0x{ins['pc']:03x}: {bytes_hex:<22}"
    if not ins["valid"]:
        return head + f" <invalid {ins['icode']:x}{ins['ifun']:x}>"  # 非法指令直接标记
    name = INSTR_NAMES.get(ins["icode"], "unk")
    parts = [name]  # 指令名称
    if ins["has_reg"]:
        parts.append(f"rA={reg_name(ins['rA'])} rB={reg_name(ins['rB'])}")  # 展示寄存器
    if ins["has_valC"]:
        parts.append(f"valC={to_s64(ins['valC'])} (0x{ins['valC']:x})")    # 展示立即数
    return head + " " + " | ".join(parts)  # 最终字符串


def dump_disasm(mem: Memory, start: int = 0, max_bytes: int = 512):
    entries = disassemble(mem, start=start, max_bytes=max_bytes)
    print("=== quick disasm (predicted lengths) ===", file=sys.stderr)  # 标题输出到 stderr
    for ins in entries:
        print(format_disasm_entry(mem, ins), file=sys.stderr)          # 每条指令一行
    print("=== end disasm ===", file=sys.stderr)                      # 结束标记


def run_sequential(mem: Memory):
    sim = Simulator(mem)  # 创建顺序解释器
    states = []           # 存放每步快照
    while sim.step(states):
        pass              # 直至 halt/异常
    return states, sim    # 返回快照列表与解释器实例


def run_sequential_with_hooks(mem: Memory, stats: StatsCollector = None, log: bool = False):
    sim = Simulator(mem)  # 创建解释器实例
    states = []           # 存放执行快照

    def hook(meta):
        # 在每条指令结束时调用：写日志 + 收集统计
        if stats:
            stats.record(meta)
        if log:
            name = INSTR_NAMES.get(meta["icode"], hex(meta["icode"]))
            pc = meta.get("pc", 0)
            binfo = ""
            if meta.get("branch_taken") is not None:
                binfo = f" branch={'T' if meta['branch_taken'] else 'N'}"
            mem_info = ""
            if meta.get("mem_read") or meta.get("mem_write"):
                mem_info = f" mem(R{meta.get('mem_read',0)}/W{meta.get('mem_write',0)})"
            print(f"[step {len(states):4d}] pc={to_s64(pc):5d} {name}{binfo}{mem_info} stat={meta.get('stat')}", file=sys.stderr)

    hook_fn = hook if (stats or log) else None  # 仅在需要时注入 hook
    while sim.step(states, hook=hook_fn):
        pass
    return states, sim    # 返回快照与模拟器


def parse_args():
    parser = argparse.ArgumentParser(description="Y86-64 simulator with sequential & pipeline modes")
    # 选择解释器或流水线模式
    parser.add_argument("--mode", choices=["sequential", "pipeline"], default="sequential", help="选择执行模型（默认顺序解释）")
    # 控制流水线最大运行周期
    parser.add_argument("--max-cycles", type=int, default=100000, help="流水线模式下的最大周期数（防止死循环）")
    # 输出每周期的简单 trace
    parser.add_argument("--trace", action="store_true", help="流水线模式：将每周期摘要输出到 stderr")
    # summary 模式：额外输出统计/概要信息
    parser.add_argument("--summary", action="store_true", help="额外输出统计信息与封装后的 JSON")
    # 是否省略流水线快照中的 MEM
    parser.add_argument("--pipeline-no-mem", action="store_true", help="流水线快照中省略 MEM（减小输出体积）")
    # 启用统计
    parser.add_argument("--stats", action="store_true", help="收集指令/内存访问统计并放入 summary 中")
    # 顺序/流水线日志开关
    parser.add_argument("--log", action="store_true", help="顺序模式打印每步简易日志；流水线模式打印退休日志")
    # 运行前输出快速反汇编
    parser.add_argument("--disasm", action="store_true", help="运行前输出一次快速反汇编（stderr）")
    return parser.parse_args()


def main():
    args = parse_args()          # 解析命令行参数
    if args.stats:
        args.summary = True      # 为了携带统计信息，强制进入 summary 模式
    text = sys.stdin.read()      # 从 stdin 读取 .yo 文本
    mem = parse_yo(text)         # 解析并加载到内存
    if args.disasm:
        dump_disasm(mem)         # 可选：运行前打印反汇编
    stats = StatsCollector() if args.stats else None  # 若需要统计则创建收集器

    if args.mode == "sequential":
        # 有统计/日志需求时使用带 hook 的顺序解释器
        runner = run_sequential_with_hooks if (stats or args.log) else run_sequential
        # 根据 runner 类型决定是否传入 hooks/stats
        states, sim = runner(mem, stats=stats, log=args.log) if runner is run_sequential_with_hooks else runner(mem)
        if args.summary:
            summary = {"steps": len(states), "last_STAT": sim.STAT}  # 执行步数与最终状态
            if stats:
                summary["stats"] = stats.summary()                   # 附加统计结果
            payload = {"mode": "sequential", "states": states, "summary": summary}  # 汇总输出
            json.dump(payload, sys.stdout, indent=4)  # 序列化到 stdout
        else:
            json.dump(states, sys.stdout, indent=4)   # 仅输出状态序列
    else:
        # 创建流水线模拟器并运行
        pipe = PipelineSimulator(mem, max_cycle=args.max_cycles, trace=args.trace, dump_mem=not args.pipeline_no_mem, stats=stats, retire_log=args.log)
        timeline = pipe.run()  # 周期级快照序列
        payload = {"mode": "pipeline", "cycles": timeline, "summary": pipe.summary()}  # 包含每周期快照和概要
        if stats:
            payload["summary"]["stats"] = stats.summary()  # 追加统计信息
        json.dump(payload if args.summary else timeline, sys.stdout, indent=4)  # 依据 summary 开关选择输出格式


if __name__ == "__main__":
    main()  # 入口：从 stdin 读取 .yo 并运行
