#pragma once
#include <bits/stdc++.h>
#include "ntt.cpp" // 依赖板子 2 的 NTT 结构体 (仅模块 2 需要，模块 1 与模块 3 可独立使用)
using namespace std;

using ll = long long;

/**
 * 斯特林数 (O(N^2) 递推打表 + NTT 单行求解 + O(K log N) 单点求值)
 */

// 模块 1: O(N^2) 斯特林数打表 (适合 N <= 5000，需频繁查任意 (n, k))
struct StirlingTable {
    const int MOD = 998244353;
    int n = 0;
    vector<vector<int>> s1, s2; // s1: 第一类 [n, k], s2: 第二类 {n, k}

    StirlingTable(int max_n = 0) {
        if (max_n >= 0) build(max_n);
    }

    // 功能: 预处理 0 ~ max_n 的第一类与第二类斯特林数
    // 传参: max_n 预处理规模
    void build(int max_n) {
        if (max_n < 0) return;
        n = max_n;
        s1.assign(n + 1, vector<int>(n + 1, 0));
        s2.assign(n + 1, vector<int>(n + 1, 0));

        s1[0][0] = s2[0][0] = 1;
        for (int i = 1; i <= n; ++i) {
            for (int j = 1; j <= i; ++j) {
                s1[i][j] = (s1[i - 1][j - 1] + 1LL * (i - 1) * s1[i - 1][j]) % MOD;
                s2[i][j] = (s2[i - 1][j - 1] + 1LL * j * s2[i - 1][j]) % MOD;
            }
        }
    }

    // 功能: 查询第一类斯特林数 [x, y] (x 个元素划分为 y 个非空圆排列)
    int query_s1(int x, int y) const {
        if (x < 0 || y < 0 || y > x || x > n) return 0;
        return s1[x][y];
    }

    // 功能: 查询第二类斯特林数 {x, y} (x 个元素划分为 y 个非空集合)
    int query_s2(int x, int y) const {
        if (x < 0 || y < 0 || y > x || x > n) return 0;
        return s2[x][y];
    }
};

// 模块 2: 快速单行求解 (适合 N <= 10^5，只需固定行的全部列，依赖板子 2 的 NTT)
struct StirlingRow {
    const int MOD = 998244353;

    // 功能: NTT 卷积求第二类斯特林数第 n 行全部结果 (O(N log N))
    // 传参: n 行号, ntt 板子 2 的 NTT 实例
    // 返回: 长度为 n + 1 的向量 res，res[k] 即为 {n, k} % MOD (0 <= k <= n)
    vector<int> row_s2(int n, const NTT& ntt) const {
        if (n == 0) return {1};

        vector<int> fac(n + 1, 1), ifac(n + 1, 1);
        for (int i = 1; i <= n; ++i) fac[i] = 1LL * fac[i - 1] * i % MOD;
        ifac[n] = ntt.inv(fac[n]);
        for (int i = n; i >= 1; --i) ifac[i - 1] = 1LL * ifac[i] * i % MOD;

        vector<int> a(n + 1), b(n + 1);
        for (int i = 0; i <= n; ++i) {
            a[i] = (i & 1) ? (MOD - ifac[i]) % MOD : ifac[i];
            b[i] = 1LL * ntt.ksm(i, n) * ifac[i] % MOD;
        }

        auto c = ntt.mult(a, b);
        c.resize(n + 1);
        return c;
    }

    // 功能: 分治 NTT 求第一类斯特林数第 n 行全部结果 (O(N log^2 N))
    // 传参: n 行号, ntt 板子 2 的 NTT 实例
    // 返回: 长度为 n + 1 的向量 res，res[k] 即为 [n, k] % MOD (0 <= k <= n)
    vector<int> row_s1(int n, const NTT& ntt) const {
        if (n == 0) return {1};
        vector<vector<int>> polys(n);
        for (int i = 0; i < n; ++i) polys[i] = {i, 1}; // 构造多项式 (x + i)
        return ntt.poly_prod(polys);
    }
};

// 模块 3: O(K log N) 容斥求单个第二类斯特林数 {n, k} (适合 k <= 2e5~1e6, 无需 NTT, 支持任意大质数模数)
struct StirlingSingle {
    int MOD = 998244353;

    StirlingSingle(int mod = 998244353) : MOD(mod) {}

    // 功能: 快速幂 a^b % MOD
    ll ksm(ll a, ll b) const {
        ll res = 1;
        a = (a % MOD + MOD) % MOD;
        for (; b > 0; b >>= 1, a = a * a % MOD) {
            if (b & 1) res = res * a % MOD;
        }
        return res;
    }

    // 功能: 容斥公式直接求单个第二类斯特林数 {n, k} % MOD (O(k log n), 空间 O(k))
    // 传参: n 元素个数 (可至 1e18), k 集合个数 (建议 k <= 2e5~1e6 且 k < MOD)
    // 返回: {n, k} % MOD
    int query_s2(ll n, int k) const {
        if (n < 0 || k < 0 || k > n) return 0;
        if (n == 0 && k == 0) return 1;
        if (k == 0) return 0;
        if (k == 1 || k == n) return 1;

        vector<int> fac(k + 1, 1), ifac(k + 1, 1);
        for (int i = 1; i <= k; ++i) fac[i] = 1LL * fac[i - 1] * i % MOD;
        ifac[k] = ksm(fac[k], MOD - 2);
        for (int i = k; i >= 1; --i) ifac[i - 1] = 1LL * ifac[i] * i % MOD;

        ll ans = 0;
        for (int j = 1; j <= k; ++j) {
            ll term = 1LL * ksm(j, n) * ifac[j] % MOD * ifac[k - j] % MOD;
            if ((k - j) & 1) ans -= term;
            else ans += term;
        }
        ans %= MOD;
        if (ans < 0) ans += MOD;
        return (int)ans;
    }
};

/*
使用示范:
    // 1. O(N^2) 打表法 (适合 N <= 5000 且需要随机查询不同行不同列的场景):
    StirlingTable st(2000);       // 预处理 0 ~ 2000 的全部第一/二类斯特林数
    int v1 = st.query_s1(4, 2);   // 11: 4 个元素分成 2 个圆排列 [4, 2]
    int v2 = st.query_s2(4, 2);   // 7 : 4 个元素分成 2 个非空集合 {4, 2}

    // 2. NTT 单行求解 (适合 N 很大、如 N <= 1e5，但只需同一行所有 k 的答案):
    NTT ntt;                      // 需要先引入板子 2 的 NTT
    StirlingRow sr;
    int n = 100000;
    vector<int> r2 = sr.row_s2(n, ntt); // 长度 n + 1: r2[k] 存第二类斯特林数 {n, k} % MOD (k = 0..n)
    vector<int> r1 = sr.row_s1(n, ntt); // 长度 n + 1: r1[k] 存第一类斯特林数 [n, k] % MOD (k = 0..n)
    // 示例查值 (若 n = 4): r2[2] == 7 ({4, 2}), r1[2] == 11 ([4, 2]), r2[0] == 0

    // 3. O(K log N) 单点求值 (只需要单个 {n, k}, k <= 2e5 且不想拖 NTT 结构体，支持任意大质数模数):
    StirlingSingle ss;                  // 默认模数 998244353; 若题目模 1e9+7 则写 StirlingSingle ss(1000000007);
    int single = ss.query_s2(200000, 100000); // 直接算出单个 {200000, 100000} % MOD (n 也支持 1e18)
*/
