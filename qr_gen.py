"""
纯 Python QR Code 生成器（零外部依赖）
仅支持 QR Version 1-10, Error Correction L, Byte mode
足够生成 B站登录二维码
"""

# GF(256) 用的对数/反对数表（用于 Reed-Solomon）
_GF_EXP = [0]*512
_GF_LOG = [0]*256
_x = 1
for i in range(255):
    _GF_EXP[i] = _x
    _GF_LOG[_x] = i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11d
for i in range(255, 512):
    _GF_EXP[i] = _GF_EXP[i - 255]

def _gf_mul(a, b):
    if a == 0 or b == 0: return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]

def _rs_gen_poly(nsym):
    g = [1]
    for i in range(nsym):
        g = _poly_mul(g, [1, _GF_EXP[i]])
    return g

def _poly_mul(p1, p2):
    r = [0] * (len(p1) + len(p2) - 1)
    for i, a in enumerate(p1):
        for j, b in enumerate(p2):
            r[i+j] ^= _gf_mul(a, b)
    return r

def _rs_encode(data, nsym):
    gen = _rs_gen_poly(nsym)
    res = [0] * (len(data) + nsym)
    res[:len(data)] = data
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j, g in enumerate(gen[1:]):
                res[i+1+j] ^= _gf_mul(g, coef)
    return res[len(data):]

# QR 规格表: version -> (total_codewords, ec_codewords_per_block, [block_counts])
# 简化：只支持 Version 1-10, EC Level L, Byte mode
_QR_TABLE = {
    1:  (26,  7,  [1]),
    2:  (44,  10, [1]),
    3:  (70,  15, [1]),
    4:  (100, 20, [1]),
    5:  (134, 26, [1]),
    6:  (172, 18, [2]),
    7:  (196, 20, [2]),
    8:  (242, 24, [2]),
    9:  (292, 30, [2]),
    10: (346, 18, [2, 2]),
}

# 容量表: version -> max data bytes (EC level L, Byte mode)
_CAPACITY = {1:17,2:32,3:53,4:78,5:106,6:134,7:154,8:192,9:230,10:271}

# 对齐图案位置
_ALIGN_POS = {
    2:[6,18],3:[6,22],4:[6,26],5:[6,30],6:[6,34],
    7:[6,22,38],8:[6,24,42],9:[6,26,46],10:[6,28,50],
}

# 掩码函数
_MASK_FNS = [
    lambda r,c: (r+c)%2==0,
    lambda r,c: r%2==0,
    lambda r,c: c%3==0,
    lambda r,c: (r+c)%3==0,
    lambda r,c: (r//2+c//3)%2==0,
    lambda r,c: (r*c)%2+(r*c)%3==0,
    lambda r,c: ((r*c)%2+(r*c)%3)%2==0,
    lambda r,c: ((r+c)%2+(r*c)%3)%2==0,
]

def _version_for(data_len):
    for v in range(1, 11):
        if data_len <= _CAPACITY.get(v, 0):
            return v
    return None

def _encode_data(data_bytes, version):
    """将数据编码为 QR 数据码字"""
    total, ec_per_block, blocks = _QR_TABLE[version]
    data_capacity = total - ec_per_block * sum(blocks)

    bits = []
    # Mode indicator: Byte = 0100
    bits.extend([0,1,0,0])
    # Character count (8 bits for V1-9)
    cnt_bits = 8
    for i in range(cnt_bits-1, -1, -1):
        bits.append((len(data_bytes) >> i) & 1)
    # Data
    for b in data_bytes:
        for i in range(7, -1, -1):
            bits.append((b >> i) & 1)
    # Terminator
    for _ in range(min(4, data_capacity*8 - len(bits))):
        bits.append(0)
    # Pad to byte boundary
    while len(bits) % 8:
        bits.append(0)
    # Pad bytes
    pad_bytes = [0xEC, 0x11]
    pi = 0
    while len(bits) < data_capacity * 8:
        for bit_pos in range(7, -1, -1):
            bits.append((pad_bytes[pi % 2] >> bit_pos) & 1)
        pi += 1

    codewords = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in range(8):
            if i+b < len(bits):
                val = (val << 1) | bits[i+b]
            else:
                val <<= 1
        codewords.append(val)
    return codewords[:data_capacity]

def _interleave(data_cw, ec_cw, blocks):
    """交错码字"""
    result = []
    max_block_len = max(len(b) for b in data_cw)
    for i in range(max_block_len):
        for block in data_cw:
            if i < len(block):
                result.append(block[i])
    max_ec_len = len(ec_cw[0]) if ec_cw else 0
    for i in range(max_ec_len):
        for block in ec_cw:
            if i < len(block):
                result.append(block[i])
    return result

def _place_modules(matrix, size, codewords):
    """放置码字到矩阵"""
    bit_idx = 0
    total_bits = len(codewords) * 8

    # 从右向左，向上/向下交替
    col = size - 1
    upward = True
    while col >= 0:
        if col == 6: col -= 1  # 跳过垂直定时图案
        if col < 0: break

        rows = range(size-1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in [0, -1]:
                c = col + dc
                if c < 0: continue
                if matrix[row][c] is not None: continue
                if bit_idx < total_bits:
                    byte_val = codewords[bit_idx // 8]
                    bit_val = (byte_val >> (7 - bit_idx % 8)) & 1
                    matrix[row][c] = bit_val
                    bit_idx += 1
                else:
                    matrix[row][c] = 0
        col -= 2
        upward = not upward

def _reserve_format(matrix, size):
    """保留格式信息区域"""
    # 水平格式: row 8, cols 0-8 (跳过定时)
    for i in range(9):
        if matrix[8][i] is None: matrix[8][i] = -1
    # 垂直格式: col 8, rows 0-8
    for i in range(9):
        if matrix[i][8] is None: matrix[i][8] = -1

def _reserve_version(matrix, size, version):
    """保留版本信息区域（V7+）"""
    if version < 7: return
    for i in range(6):
        for j in range(3):
            if matrix[size-11+j][i] is None: matrix[size-11+j][i] = -1
            if matrix[i][size-11+j] is None: matrix[i][size-11+j] = -1

def _apply_mask(matrix, size, mask_idx):
    """应用掩码（跳过功能区域）"""
    fn = _MASK_FNS[mask_idx]
    for r in range(size):
        for c in range(size):
            if matrix[r][c] in (None, -1): continue
            # 检查是否是功能区域
            if _is_function(r, c, size):
                continue
            if fn(r, c):
                matrix[r][c] ^= 1

def _is_function(r, c, size):
    """判断是否是功能区域（定位、定时、对齐、格式）"""
    # 三个定位图案
    if r < 9 and c < 9: return True
    if r < 9 and c >= size-8: return True
    if r >= size-8 and c < 9: return True
    # 定时
    if r == 6 or c == 6: return True
    return False

def _write_format(matrix, size, mask_idx):
    """写入格式信息"""
    # EC=L (01) + mask pattern
    data = (0b01 << 3) | mask_idx
    # BCH(15,5) 编码
    val = data << 10
    gen = 0b10100110111
    tmp = val
    for i in range(4, -1, -1):
        if tmp & (1 << (i + 10)):
            tmp ^= gen << i
    format_bits = (val | tmp) ^ 0b101010000010010

    # 放置格式位
    # 水平（左上角 + 右上角）
    h_pos = [(8,0),(8,1),(8,2),(8,3),(8,4),(8,5),(8,7),(8,8),
             (7,8),(5,8),(4,8),(3,8),(2,8),(1,8),(0,8)]
    for i, (r,c) in enumerate(h_pos):
        matrix[r][c] = (format_bits >> (14-i)) & 1

    # 垂直（左上角 + 左下角）
    v_pos = [(0,8),(1,8),(2,8),(3,8),(4,8),(5,8),(7,8),(8,8),
             (8,7),(8,5),(8,4),(8,3),(8,2),(8,1),(8,0)]
    for i, (r,c) in enumerate(v_pos):
        matrix[r][c] = (format_bits >> (14-i)) & 1

def generate_qr_matrix(data: str) -> list:
    """
    生成 QR Code 矩阵
    data: 要编码的字符串
    返回: 二维 bool 列表（True=黑, False=白）
    """
    data_bytes = data.encode('utf-8')
    version = _version_for(len(data_bytes))
    if version is None:
        raise ValueError(f"数据太长（{len(data_bytes)} 字节），最大支持约 271 字节")

    size = version * 4 + 17
    # 初始化矩阵
    matrix = [[None]*size for _ in range(size)]

    # 1. 放置定位图案
    for pos_r, pos_c in [(0,0), (0,size-7), (size-7,0)]:
        for r in range(7):
            for c in range(7):
                val = 1 if (r in (0,6) or c in (0,6) or (2<=r<=4 and 2<=c<=4)) else 0
                matrix[pos_r+r][pos_c+c] = val
        # 分隔符
        for i in range(8):
            for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                nr, nc = pos_r+3+dr*(4 if i<4 else -4 if i<8 else 0), pos_c+3+dc*(4 if i<4 else -4 if i<8 else 0)
        # 分隔符（简化：在定位图案周围填白）
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = pos_r+dr, pos_c+dc
                if 0 <= r < size and 0 <= c < size and matrix[r][c] is None:
                    matrix[r][c] = 0

    # 2. 定时图案
    for i in range(8, size-8):
        if matrix[6][i] is None: matrix[6][i] = 1 if i%2==0 else 0
        if matrix[i][6] is None: matrix[i][6] = 1 if i%2==0 else 0

    # 3. 对齐图案
    if version >= 2:
        positions = _ALIGN_POS.get(version, [])
        for ar in positions:
            for ac in positions:
                if matrix[ar][ac] is not None: continue  # 跳过与定位图案重叠的
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        val = 1 if (abs(dr)==2 or abs(dc)==2 or (dr==0 and dc==0)) else 0
                        matrix[ar+dr][ac+dc] = val

    # 4. 保留格式/版本区域
    _reserve_format(matrix, size)
    _reserve_version(matrix, size, version)

    # 5. 编码数据 + EC
    data_cw = _encode_data(data_bytes, version)
    _, ec_per, block_counts = _QR_TABLE[version]

    # 分块
    blocks = []
    idx = 0
    block_data_len = len(data_cw) // sum(block_counts)
    extra = len(data_cw) % sum(block_counts)
    for bi, bc in enumerate(block_counts):
        for _ in range(bc):
            blen = block_data_len + (1 if bi < extra else 0)
            blocks.append(data_cw[idx:idx+blen])
            idx += blen

    # EC
    ec_blocks = []
    for block in blocks:
        ec_blocks.append(_rs_encode(block, ec_per))

    # 交错
    interleaved = _interleave(blocks, ec_blocks, block_counts)

    # 6. 放置码字
    _place_modules(matrix, size, interleaved)

    # 7. 选择最佳掩码（简单：选第一个）
    _apply_mask(matrix, size, 0)
    _write_format(matrix, size, 0)

    # 8. 填充剩余 None 为 0
    for r in range(size):
        for c in range(size):
            if matrix[r][c] is None:
                matrix[r][c] = 0

    return [[bool(v) for v in row] for row in matrix]
