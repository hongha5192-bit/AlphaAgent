import multiprocessing
multiprocessing.set_start_method("fork", force=True)

import qlib

qlib.init(provider_uri="~/.qlib/qlib_data/vn_data")
from qlib.data import D


def main():
    instruments = D.instruments(market="vn100")
    fields = ["$open", "$close", "$high", "$low", "$volume", "$net_foreign_val", "$net_foreign_vol"]
    data = D.features(instruments, fields, freq="day").swaplevel().sort_index().loc["2016-01-01":].sort_index()

    data["$return"] = data.groupby(level=0)["$close"].pct_change().fillna(0)

    print(data)

    data.to_hdf("./daily_pv_all.h5", key="data")

    # Debug subset: first 50 instruments
    fields = ["$open", "$close", "$high", "$low", "$volume", "$net_foreign_val", "$net_foreign_vol"]
    data = (
        (
            D.features(instruments, fields, freq="day")
            .swaplevel()
            .sort_index()
        )
        .swaplevel()
        .loc[data.reset_index()["instrument"].unique()[:50]]
        .swaplevel()
        .sort_index()
    )

    data["$return"] = data.groupby(level=0)["$close"].pct_change().fillna(0)
    print(data)
    data.to_hdf("./daily_pv_debug.h5", key="data")


if __name__ == "__main__":
    main()
