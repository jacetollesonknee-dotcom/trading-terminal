"""CAN SLIM daily engine.

A rules-based implementation of William J. O'Neil's CAN SLIM method
(long side) and his short-selling rules, run as a pre-market / post-market
batch job. Pure functions live in :mod:`canslim.indicators`,
:mod:`canslim.market`, :mod:`canslim.technicals`, :mod:`canslim.scoring`;
I/O lives in :mod:`canslim.data` and :mod:`canslim.fundamentals`; the
orchestrator is :mod:`canslim.run`.

IBD's proprietary ratings (Composite, RS Rating, Acc/Dist, Group Rank) are
NOT available from free data. This engine computes transparent proxies and
labels them as such in every report.
"""
